#!/usr/bin/env python3
"""Audit a blind agent's transcript: list every tool call whose input touched a forbidden path.

  scripts/blind-audit.py <transcript.jsonl> [--forbid <regex>]...

A blind oracle or spec agent never reads the implementation; one read voids the blindness. The transcript is Claude
Code's JSONL (~/.claude/projects/<project>/<session>.jsonl; a subagent's lives under <session>/subagents/).

Forbidden by default, from project.env: HUMAN_REPO and LEAD_WORKTREE (absolute, as written, from the repo root, under
~), a `$HUMAN_REPO` or `$LEAD_WORKTREE` expansion, either folder name as a whole string value (a semantic-search
collection), and every path in BLIND_FORBID (harness dirs holding values derived from the implementation, such as
golden outputs). Each --forbid regex adds to the defaults.

Only tool-call inputs are judged (what the agent asked to read or run), never tool results. Reporting tools are
skipped, and a write is judged by its path alone: its content is the agent's own text. Hits are for review: a read of
the human repo's README is harmless, and a recursive grep from a root above it reads source without naming it.

Exit 0 no hits, 1 any hit, 2 usage, an unreadable file, or no tool call found (nothing was audited).
"""
import json
import os
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from lint import ROOT, project_env  # noqa: E402

REPORTING = {"SubagentHandback", "SendMessage"}
WRITING = {"Write", "Edit", "NotebookEdit"}
PATH_END = r"(?=[/\"'\s:;,)\]}|]|$)"
PATH_START = r"(?:^|(?<=[\"'\s=:(,;|]))"
SHOWN = 300


def path_patterns(raw, root, home):
    """Regexes for one configured path: absolute, as written, relative to the root, under ~, and its folder name."""
    path = Path(raw) if os.path.isabs(raw) else root / raw
    absolute = Path(os.path.normpath(path))
    forms = {str(absolute), os.path.normpath(raw), os.path.relpath(absolute, root)}
    if home and absolute.is_relative_to(home):
        forms.add("~/" + str(absolute.relative_to(home)))
    forms.discard(".")
    out = [PATH_START + r"(?:\./)?" + re.escape(f) + PATH_END for f in sorted(forms)]
    out.append(re.escape(json.dumps(absolute.name)))
    return out


def default_patterns(env, root, home):
    out = []
    for name in ("HUMAN_REPO", "LEAD_WORKTREE"):
        if env.get(name):
            out += path_patterns(env[name], root, home)
            out.append(r"\$\{?" + name + r"\b")
    for raw in env.get("BLIND_FORBID", "").split():
        out += path_patterns(raw, root, home)
    return out


def tool_inputs(lines):
    """(line number, tool name, input as JSON text) for every tool call in the transcript."""
    for n, line in enumerate(lines, 1):
        try:
            rec = json.loads(line)
        except json.JSONDecodeError:
            continue
        content = (rec.get("message") or {}).get("content") if isinstance(rec, dict) else None
        if not isinstance(content, list):
            continue
        for part in content:
            if not (isinstance(part, dict) and part.get("type") == "tool_use"):
                continue
            name, given = part.get("name"), part.get("input") or {}
            if name in REPORTING:
                continue
            if name in WRITING and isinstance(given, dict):
                given = {k: given.get(k) for k in ("file_path", "notebook_path") if k in given}
            yield n, name, json.dumps(given)


def parse(args):
    """(transcript, extra regexes) or None on bad usage."""
    if not args or args[0].startswith("-"):
        return None
    transcript, extra, rest = args[0], [], args[1:]
    while rest:
        if rest[0] != "--forbid" or len(rest) < 2:
            return None
        extra.append(rest[1])
        rest = rest[2:]
    return transcript, extra


def main(args):
    parsed = parse(args)
    if parsed is None:
        print(__doc__, file=sys.stderr)
        return 2
    transcript, extra = parsed
    try:
        lines = Path(transcript).read_text(encoding="utf-8").splitlines()
    except (OSError, UnicodeDecodeError) as e:
        print(f"blind-audit: cannot read {transcript}: {e}", file=sys.stderr)
        return 2
    home = Path(os.environ["HOME"]) if os.environ.get("HOME") else None
    sources = default_patterns(project_env(ROOT), ROOT, home) + extra
    try:
        patterns = [re.compile(p) for p in sources]
    except re.error as e:
        print(f"blind-audit: bad --forbid regex: {e}", file=sys.stderr)
        return 2
    if not patterns:
        print("blind-audit: nothing forbidden: set HUMAN_REPO in project.env or pass --forbid", file=sys.stderr)
        return 2
    calls = hits = 0
    for n, name, text in tool_inputs(lines):
        calls += 1
        hit = next((p for p in patterns if p.search(text)), None)
        if hit:
            hits += 1
            print(f"HIT line {n} {name}: {hit.pattern}: {text[:SHOWN]}")
    if calls == 0:
        print(f"blind-audit: no tool calls in {transcript}; not a Claude Code transcript, or nothing to audit",
              file=sys.stderr)
        return 2
    print(f"blind-audit: {calls} tool calls, {hits} hits")
    return 1 if hits else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
