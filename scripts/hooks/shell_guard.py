#!/usr/bin/env python3
"""Claude Code PreToolUse guards behind scripts/hooks/no-rm-rf.sh and guard-human-repo.sh. Best effort: they catch
slips, not adversaries. Branch protection on the human's remote is the hard boundary.

  shell_guard.py no-rm-rf     Bash
  shell_guard.py human-repo   Edit, Write, MultiEdit, NotebookEdit, Bash

stdin is the hook JSON ({"tool_name", "tool_input", "cwd"}). Exit 0 allows; exit 2 refuses with the reason on stderr.
Fails closed (exit 2): stdin empty or not a JSON object, tool_input missing, and for human-repo a HUMAN_REPO that is
unset or empty (the environment wins, else project.env; relative to this repo's root). LEAD_WORKTREE and LEAD_BRANCH
come from the same places.

no-rm-rf refuses rm -r/-R/--recursive, find -delete or -exec/-execdir/-ok rm, rsync --delete* (its destination) and
git clean without -n/--dry-run (its paths, else where it runs), unless every target is a literal path resolving
inside <root>/sessions/<session>/scratch, <root>/.run/tmp or <root>/.run/out. A target holding $, `, a glob or ~ is
refused, and so is any xargs rm.

human-repo refuses when the path resolves under HUMAN_REPO and not under LEAD_WORKTREE (a worktree may sit inside it):
  - Edit/Write/MultiEdit/NotebookEdit file_path or notebook_path (realpath)
  - redirects > and >>, tee operands, dd of=
  - sed -i, perl -i, awk/gawk -i inplace on any operand
  - rm, rmdir, mv, touch, mkdir, chmod, chown, truncate, ln, unlink on any operand
  - cp/install destination (last operand or -t), rsync destination; tar -C (else the cwd) when extracting; unzip -d
    (else the cwd) unless listing or testing; patch -d (else the cwd) unless --dry-run
  - git anything but reads, with global options peeled (-C, -c, --git-dir, --work-tree, --no-pager, -P, ...)
  - except `git worktree add <LEAD_WORKTREE>` checking out or creating LEAD_BRANCH: the one-time lead setup
Allowed: reading the human repo and running tests or tools in it (python, pytest, go test, npm test, cargo test).

Lead: LEAD_WORKTREE is a worktree of HUMAN_REPO on LEAD_BRANCH. Files there are the agents' to write, and git there
too, except what would move a branch other than LEAD_BRANCH (the refs are the human repo's) or take the worktree off it:
  - checkout/switch to anything but LEAD_BRANCH, or with -b/-B/-c/-C/--orphan/--detach (checkout with -- restores
    paths and is allowed)
  - branch -f on another branch; -d/-D/-m/-M/-c/-C naming one
  - push --all/--mirror/--tags/--delete/--prune, or a refspec whose destination is not LEAD_BRANCH or HEAD
  - rebase --update-refs, or naming a branch to rebase other than LEAD_BRANCH (`git rebase main` rebases lead: fine)
  - fetch/pull with a src:dst refspec whose dst is not LEAD_BRANCH
  - update-ref on another ref; symbolic-ref HEAD pointed elsewhere
With LEAD_WORKTREE set and LEAD_BRANCH empty, every branch counts as another branch.
Build output is scripts/run.sh's job (out-of-tree caches) and the gate's (snapshots), not this hook's.

Parsing: shlex, split at ; && || | & ( ) and newlines; wrappers peeled (sudo, env, nice, timeout, nohup, command,
VAR=x, scripts/run.sh); `bash -c`, `sh -c` and `eval` strings checked recursively; `cd <literal>` followed. For
human-repo, $HUMAN_REPO, $HOME, ~ and variables set earlier in the command by `VAR=x` or `export VAR=x` are
expanded; other variables are not. A heredoc body is read as commands.
"""
import json
import os
import re
import shlex
import sys

ROOT = os.path.realpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
KEYWORDS = {"{", "}", "!", "if", "then", "else", "elif", "fi", "do", "done", "while", "until", "time", "exec"}
SHELLS = {"bash", "sh", "zsh", "dash", "ksh"}
UNSAFE = re.compile(r"[$`*?\[{~]")
ASSIGN = re.compile(r"^([A-Za-z_]\w*)=(.*)$", re.S)
WRAPPERS = {"sudo": ("-u", "-g"), "command": (), "nohup": (), "nice": ("-n",), "env": ("-u", "-C", "-S"),
            "timeout": ("-k", "-s"), "run.sh": ("-t", "-l")}
WRITERS = {"tee", "rm", "rmdir", "mv", "touch", "mkdir", "chmod", "chown", "truncate", "ln", "unlink"}


def commands(command):
    """Simple commands as (argv, output redirect targets). Input redirect and fd-dup targets are dropped."""
    lexer = shlex.shlex(command.replace("\n", " ; "), posix=True, punctuation_chars=True)
    lexer.whitespace_split = True
    try:
        toks = list(lexer)
    except ValueError:
        toks = command.replace("\n", " ; ").split()
    out, argv, writes, i = [], [], [], 0
    while i < len(toks):
        tok = toks[i]
        if tok and set(tok) <= set("();<>|&"):
            if "<" in tok or ">" in tok:
                if argv and argv[-1].isdigit():
                    argv.pop()
                if ">" in tok and not tok.endswith("&") and i + 1 < len(toks):
                    writes.append(toks[i + 1])
                i += 2
                continue
            if argv or writes:
                out.append((argv, writes))
            argv, writes = [], []
        else:
            argv.append(tok)
        i += 1
    if argv or writes:
        out.append((argv, writes))
    return out


def drop_options(argv, valued=()):
    i = 0
    while i < len(argv) and argv[i].startswith("-") and argv[i] != "--":
        i += 2 if argv[i] in valued else 1
    return argv[i + 1:] if i < len(argv) and argv[i] == "--" else argv[i:]


def unwrap(argv, env):
    """Peel keywords, VAR=x prefixes and wrappers. Returns (argv, env plus the prefixes)."""
    env = dict(env)
    while argv:
        name, m = os.path.basename(argv[0]), ASSIGN.match(argv[0])
        if argv[0] in KEYWORDS:
            argv = argv[1:]
        elif m:
            env[m.group(1)] = m.group(2)
            argv = argv[1:]
        elif name in WRAPPERS:
            argv = drop_options(argv[1:], WRAPPERS[name])
            argv = argv[1:] if name == "timeout" else argv
        else:
            break
    return argv, env


def walk(command, cwd, check, expand, env=None):
    """First refusal from check(argv, writes, cwd) over every simple command, or None. cwd None means unknown."""
    env = dict(env or {})
    for raw, writes in commands(command):
        argv, cmd_env = unwrap(raw, env)
        if not argv or argv[0] == "export":
            env = cmd_env
            for k, v in (ASSIGN.match(a).groups() for a in argv[1:] if ASSIGN.match(a)):
                env[k] = v
            if not writes:
                continue
        argv = [expand(a, cmd_env) for a in argv]
        writes = [expand(w, cmd_env) for w in writes]
        if argv and argv[0] in ("cd", "pushd"):
            target = argv[1] if len(argv) > 1 else None
            cwd = None if target is None or UNSAFE.search(target) else resolve(target, cwd)
            continue
        name = os.path.basename(argv[0]) if argv else ""
        inner = " ".join(argv[1:]) if name == "eval" else None
        if name in SHELLS:
            inner = next((argv[i + 1] for i, a in enumerate(argv[1:-1], 1) if re.match(r"^-[a-z]*c[a-z]*$", a)), None)
        why = walk(inner, cwd, check, expand, cmd_env) if inner is not None else check(argv, writes, cwd)
        if why:
            return why
    return None


def resolve(path, cwd):
    if os.path.isabs(path):
        return os.path.realpath(path)
    return os.path.realpath(os.path.join(cwd, path)) if cwd else None


def inside(path, root):
    return path is not None and (path == root or path.startswith(root.rstrip(os.sep) + os.sep))


def operands(argv):
    return [a for a in argv[1:] if not a.startswith("-")]


def option_value(argv, *names):
    for i, a in enumerate(argv):
        if a in names and i + 1 < len(argv):
            return argv[i + 1]
        if "=" in a and a.split("=", 1)[0] in names:
            return a.split("=", 1)[1]
    return None


GIT_GLOBAL_FLAGS = {"--no-pager", "-P", "--paginate", "-p", "--no-optional-locks", "--bare", "--no-replace-objects",
                    "--literal-pathspecs", "--glob-pathspecs", "--noglob-pathspecs", "--icase-pathspecs",
                    "--no-advice", "--no-lazy-fetch"}
GIT_GLOBAL_VALUED = {"-C", "-c", "--git-dir", "--work-tree", "--namespace", "--exec-path", "--config-env",
                     "--super-prefix"}
GIT_READ = {"status", "log", "diff", "show", "rev-parse", "ls-files", "ls-tree", "blame", "grep", "cat-file",
            "describe", "shortlog", "rev-list", "for-each-ref", "name-rev", "merge-base", "help", "version",
            "whatchanged", "show-ref", "count-objects", "check-ignore", "var", "show-branch", "range-diff",
            "cherry", "ls-remote", "verify-commit", "verify-tag", "fsck"}
GIT_READ_ARGS = {"branch": {"--list", "-l", "-a", "-r", "-v", "-vv", "--show-current", "--all", "--remotes",
                            "--contains", "--merged", "--no-merged"},
                 "stash": {"list", "show"}, "worktree": {"list"}, "remote": {"-v", "show", "get-url"},
                 "tag": {"-l", "--list", "-v", "--verify", "--contains", "--points-at"},
                 "submodule": {"status", "summary"}, "reflog": {"show"}}
GIT_CONFIG_GET = {"--get", "--get-all", "--get-regexp", "--get-urlmatch", "--list", "-l", "get", "list"}
GIT_CONFIG_WRITE = {"--unset", "--unset-all", "--add", "--replace-all", "--rename-section", "--remove-section",
                    "-e", "--edit", "set", "unset", "rename-section", "remove-section", "edit"}


def git_parse(argv, cwd):
    """(subcommand args, places): every global option peeled; places are the directories it acts on (None unknown)."""
    rest, where, places = argv[1:], cwd, []
    while rest and rest[0].startswith("-"):
        opt, value, step = rest[0], None, 1
        if "=" in opt and opt.split("=", 1)[0] in GIT_GLOBAL_VALUED:
            opt, value = opt.split("=", 1)
        elif opt in GIT_GLOBAL_VALUED:
            value, step = (rest[1] if len(rest) > 1 else None), 2
        elif opt not in GIT_GLOBAL_FLAGS:
            break
        if opt == "-C" and value is not None:
            where = resolve(value, where) if not UNSAFE.search(value) else None
        elif opt in ("--work-tree", "--git-dir") and value is not None:
            places.append(resolve(value, where) if not UNSAFE.search(value) else None)
        rest = rest[step:]
    return rest, [where, *places]


def git_operands(args, valued=()):
    """Operands of a git subcommand's args, skipping option values; everything after -- is an operand too."""
    out, i = [], 0
    while i < len(args):
        a = args[i]
        if a == "--":
            return out + args[i + 1:]
        if a.startswith("-"):
            i += 2 if a in valued else 1
            continue
        out.append(a)
        i += 1
    return out


def short_ref(ref):
    return ref[len("refs/heads/"):] if ref.startswith("refs/heads/") else ref


def lead_git_problem(rest, branch, push_remotes=None):
    """Why a git subcommand run in the lead worktree would move a branch other than LEAD_BRANCH, or None."""
    sub, args = rest[0], rest[1:]
    flags = {a.split("=", 1)[0] for a in args if a.startswith("-")}
    ours = (lambda ref: branch is not None and short_ref(ref) == branch)
    if sub in ("checkout", "switch"):
        if sub == "checkout" and "--" in args:
            return None
        if "-" in args:
            return f"git {sub} -: the lead worktree stays on LEAD_BRANCH"
        if flags & {"-b", "-B", "-c", "-C", "--orphan", "--detach", "-d"}:
            return f"git {sub} {' '.join(sorted(flags))} takes the lead worktree off LEAD_BRANCH"
        ops = git_operands(args, {"--conflict", "-t", "--track"})
        return f"git {sub} {ops[0]}: the lead worktree stays on LEAD_BRANCH" if ops and not ours(ops[0]) else None
    if sub == "branch":
        ops = git_operands(args, {"-u", "--set-upstream-to", "--sort", "--format", "--points-at", "--contains",
                                  "--merged", "--no-merged"})
        if flags & {"-f", "--force"} and ops and not ours(ops[0]):
            return f"git branch -f {ops[0]}: moves a branch that is not LEAD_BRANCH"
        if flags & {"-d", "-D", "--delete", "-m", "-M", "--move", "-c", "-C", "--copy"} and \
                any(not ours(o) for o in ops):
            return "git branch delete, rename or copy on a branch that is not LEAD_BRANCH"
        return None
    if sub == "push":
        ops = git_operands(args, {"-o", "--push-option", "--repo", "--receive-pack", "--exec"})
        repo_opt = option_value(args, "--repo")
        if push_remotes is not None:
            if not push_remotes:
                return "git push refused: LEAD_PUSH_REMOTES=none (push PR branches from HUMAN_REPO instead)"
            remote = repo_opt or (ops[0] if ops else None)
            if not remote or remote not in push_remotes:
                allowed = ", ".join(sorted(push_remotes))
                return f"git push to {remote or '(default)'}: LEAD_PUSH_REMOTES allows only {allowed}"
        bad = flags & {"--all", "--branches", "--mirror", "--tags", "--delete", "-d", "--prune"}
        if bad:
            return f"git push {' '.join(sorted(bad))} reaches past LEAD_BRANCH"
        for spec in (ops if repo_opt else ops[1:]):
            src, _, dst = spec.lstrip("+").partition(":")
            dst = dst if ":" in spec else src
            if not src or not (ours(dst) or dst == "HEAD"):
                return f"git push {spec}: only LEAD_BRANCH is pushed from the lead worktree"
        return None
    if sub == "rebase":
        if "--update-refs" in flags:
            return "git rebase --update-refs moves branches other than LEAD_BRANCH"
        ops = git_operands(args, {"--onto", "-s", "--strategy", "-X", "--strategy-option", "-x", "--exec"})
        return f"git rebase of {ops[1]}: only LEAD_BRANCH is rebased" if len(ops) > 1 and not ours(ops[1]) else None
    if sub in ("fetch", "pull"):
        for spec in git_operands(args, {"-o", "--server-option", "--depth", "--upload-pack", "-j", "--jobs"})[1:]:
            dst = spec.lstrip("+").partition(":")[2]
            if dst and not ours(dst):
                return f"git {sub} {spec}: writes a branch that is not LEAD_BRANCH"
        return None
    if sub == "update-ref":
        ops = git_operands(args, {"-m"})
        return f"git update-ref {ops[0]}: only LEAD_BRANCH moves" if ops and not ours(ops[0]) else None
    if sub == "symbolic-ref":
        ops = git_operands(args, {"-m"})
        if len(ops) > 1 and not ours(ops[1]):
            return f"git symbolic-ref {ops[0]} {ops[1]}: the lead worktree stays on LEAD_BRANCH"
    return None


def lead_setup(rest, cwd, bounds):
    """`git worktree add <LEAD_WORKTREE> ...` that checks out or creates LEAD_BRANCH: the one-time lead setup."""
    if len(rest) < 2 or rest[:2] != ["worktree", "add"] or not bounds.lead or not bounds.branch:
        return False
    args = rest[2:]
    made = option_value(args, "-b", "-B")
    ops = git_operands(args, {"-b", "-B", "--reason"})
    if not ops or resolve(ops[0], cwd) != bounds.lead:
        return False
    return made == bounds.branch if made is not None else (len(ops) > 1 and short_ref(ops[1]) == bounds.branch)


def git_problem(argv, cwd, bounds):
    rest, places = git_parse(argv, cwd)
    if not rest:
        return None
    if not any(bounds.human(p) for p in places):
        if bounds.lead and any(inside(p, bounds.lead) for p in places):
            return lead_git_problem(rest, bounds.branch, bounds.push_remotes)
        return None
    if lead_setup(rest, places[0], bounds):
        return None
    sub, args = rest[0], set(rest[1:])
    if sub == "archive":
        out = option_value(rest, "-o", "--output")
        return "git archive -o into the human repo" if out and bounds.human(resolve(out, cwd)) else None
    if sub in GIT_READ:
        return None
    if sub == "config" and not GIT_CONFIG_WRITE & args and (GIT_CONFIG_GET & args or len(operands(rest)) == 1):
        return None
    allowed = GIT_READ_ARGS.get(sub)
    if allowed is not None and ((not args and sub in ("branch", "remote", "tag", "reflog")) or allowed & args):
        return None
    return f"git {sub} in the human repo"


class Bounds:
    """HUMAN_REPO, and the lead worktree carved out of it: human(path) is True only for the human's own files."""

    def __init__(self, hr, lead, branch, push_remotes=None):
        self.hr, self.lead, self.branch, self.push_remotes = hr, lead, branch, push_remotes

    def human(self, path):
        return inside(path, self.hr) and not (self.lead and inside(path, self.lead))


def human_check(bounds):
    def under(path, cwd):
        return not path.startswith("/dev/") and bounds.human(resolve(path, cwd))

    def check(argv, writes, cwd):
        if any(under(w, cwd) for w in writes):
            return "redirect into the human repo"
        if not argv:
            return None
        name, ops = os.path.basename(argv[0]), operands(argv)
        hit = any(under(p, cwd) for p in ops)
        in_place = {"sed": r"^(-[a-zA-Z]*i|--in-place)", "perl": r"^-[a-zA-Z]*i"}.get(name)
        if in_place and hit and any(re.match(in_place, a) for a in argv[1:]):
            return f"{name} -i on a file in the human repo"
        if name in ("awk", "gawk") and hit and {"inplace", "-iinplace", "--include=inplace"} & set(argv):
            return f"{name} -i inplace on a file in the human repo"
        if name in WRITERS and hit:
            return f"{name} on a path in the human repo"
        target = option_value(argv, "-t", "--target-directory") if name in ("cp", "install") else None
        dest = target or (ops[-1] if len(ops) > 1 else None)
        if name in ("cp", "install", "rsync") and dest and under(dest, cwd):
            return f"{name} into the human repo"
        extract = "-x" in argv or any(a in ("--extract", "--get") or re.match(r"^-?[a-zA-Z]*x", a) for a in argv[1:2])
        if name == "tar" and extract and under(option_value(argv, "-C", "--directory") or ".", cwd):
            return "tar extract into the human repo"
        if name == "unzip" and not {"-l", "-t", "-v", "-Z"} & set(argv) and under(option_value(argv, "-d") or ".", cwd):
            return "unzip into the human repo"
        if name == "patch" and "--dry-run" not in argv and \
                (under(option_value(argv, "-d", "--directory") or ".", cwd) or hit):
            return "patch in the human repo"
        if name == "dd" and any(a.startswith("of=") and under(a[3:], cwd) for a in argv[1:]):
            return "dd of= into the human repo"
        return git_problem(argv, cwd, bounds) if name == "git" else None
    return check


def deletable(target, cwd):
    """None when target is a literal path inside session scratch or .run/tmp, .run/out; else the reason."""
    if UNSAFE.search(target):
        return f"a path built from a variable, glob, ~ or substitution: {target}"
    path = resolve(target, cwd)
    if path is None:
        return f"relative path {target} after a cd this hook cannot follow"
    rel = os.path.relpath(path, ROOT).split(os.sep)
    if (len(rel) >= 3 and rel[0] == "sessions" and rel[1] not in ("..", ".") and rel[2] == "scratch") or \
            (len(rel) >= 2 and rel[0] == ".run" and rel[1] in ("tmp", "out")):
        return None
    return f"{target} ({path}), outside session scratch and .run/tmp, .run/out"


def rm_check(argv, _writes, cwd):
    if not argv:
        return None
    name, ops, targets = os.path.basename(argv[0]), operands(argv), []
    if name == "rm" and any(a == "--recursive" or re.match(r"^-[a-zA-Z]*[rR]", a) for a in argv[1:]):
        targets = ops
    elif name == "xargs" and any(os.path.basename(a) == "rm" for a in argv[1:]):
        return "xargs rm takes its targets from stdin, which this hook cannot see"
    elif name == "find" and ("-delete" in argv or any(a in ("-exec", "-execdir", "-ok") and i + 1 < len(argv)
                                                       and os.path.basename(argv[i + 1]) == "rm"
                                                       for i, a in enumerate(argv))):
        targets = [a for a in argv[1:] if not a.startswith(("-", "(", "!"))][:1] or ["."]
    elif name == "rsync" and any(a == "--del" or a.startswith("--delete") for a in argv) and ops:
        targets = ops[-1:]
    elif name == "git":
        rest, places = git_parse(argv, cwd)
        if rest and rest[0] == "clean" and not any(a == "--dry-run" or re.match(r"^-[a-zA-Z]*n", a) for a in rest[1:]):
            if places[0] is None:
                return "git clean after a cd or -C this hook cannot follow"
            targets = [os.path.join(places[0], t) for t in operands(rest)] or [places[0]]
    return next((f"recursive delete of {why}" for t in targets if (why := deletable(t, cwd))), None)


DEV_REF = re.compile(r"\$\{?DEV\}?\b")


def raw_setting(key):
    """KEY from the environment, else project.local.env, else project.env; None when unset or empty."""
    value = os.environ.get(key)
    if value is None:
        for name in ("project.local.env", "project.env"):
            try:
                with open(os.path.join(ROOT, name)) as f:
                    hit = next((m.group(1).strip().strip("'\"") for line in f
                                if (m := re.match(rf"^{key}=(.*)$", line.strip()))), None)
                    if hit is not None:
                        value = hit
                        break
            except OSError:
                continue
    return value or None


def setting(key):
    """KEY with $DEV expanded when DEV is set; returns None (fail closed) if an unexpanded $DEV remains."""
    value = raw_setting(key)
    if not value or key not in ("LEAD_BRANCH", "LEAD_WORKTREE") or not DEV_REF.search(value):
        return value
    dev = raw_setting("DEV")
    return DEV_REF.sub(dev, value) if dev else None


def push_remotes_setting():
    """None (unrestricted), empty set (`none`: refuse all lead pushes), or set of allowed remote names."""
    value = raw_setting("LEAD_PUSH_REMOTES")
    if not value:
        return None
    if value.strip().lower() == "none":
        return set()
    return {tok for tok in re.split(r"[\s,]+", value.strip()) if tok}


def setting_path(key):
    value = setting(key)
    if not value:
        return None
    value = value.replace("$HOME", os.environ.get("HOME", ""))
    return os.path.realpath(value if os.path.isabs(value) else os.path.join(ROOT, value))


def judge(mode, data):
    tool_input, cwd = data.get("tool_input"), data.get("cwd") or os.getcwd()
    if not isinstance(tool_input, dict):
        return f"{mode}: refused: the hook input has no tool_input; failing closed"
    if mode == "no-rm-rf":
        why = walk(tool_input.get("command") or "", cwd, rm_check, lambda t, _env: t)
        return why and (f"no-rm-rf: refused: {why}. Delete only literal paths inside {ROOT}/sessions/<session>/scratch/"
                        " or .run/tmp/, .run/out/ (scripts/clean-tmp.sh clears .run); mktemp -d a fresh dir instead.")
    hr = setting_path("HUMAN_REPO")
    if not hr:
        return "guard-human-repo: refused: HUMAN_REPO is unset or empty (environment or project.env); failing closed"
    bounds = Bounds(hr, setting_path("LEAD_WORKTREE"), setting("LEAD_BRANCH"), push_remotes_setting())
    tool = data.get("tool_name") or ""
    if tool in ("Edit", "Write", "MultiEdit", "NotebookEdit"):
        target = tool_input.get("file_path") or tool_input.get("notebook_path") or ""
        why = f"{tool} on {target}" if target and bounds.human(resolve(target, cwd)) else None
    else:
        def expand(token, env):
            known = {"HUMAN_REPO": hr, "LEAD_WORKTREE": bounds.lead or "", "HOME": os.environ.get("HOME", "")}
            for k, v in {**env, **known}.items():
                token = re.sub(r"\$\{?" + re.escape(k) + r"\}?(?!\w)", lambda _m, v=v: v, token)
            return os.path.expanduser(token)
        why = walk(tool_input.get("command") or "", cwd, human_check(bounds), expand)
    if why and ("LEAD_BRANCH" in why or "LEAD_PUSH_REMOTES" in why):
        return (f"guard-human-repo: refused: {why}. The lead worktree's refs are the human repo's: agents move "
                f"LEAD_BRANCH ({bounds.branch or 'unset'}) and nothing else. `git restore` puts files back.")
    return why and (f"guard-human-repo: refused: {why}. {hr} is the human's (HUMAN_REPO): read, build and test it, "
                    "never write it. Build ahead in LEAD_WORKTREE when lead is set, else copy into the session's "
                    "scratch/ and edit the copy.")


def main(mode):
    try:
        data = json.loads(sys.stdin.read())
    except ValueError:
        data = None
    if not isinstance(data, dict):
        why = f"{mode}: refused: the hook input on stdin is empty or not a JSON object; failing closed"
    else:
        why = judge(mode, data)
    if why:
        print(why, file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
