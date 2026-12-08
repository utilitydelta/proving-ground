#!/usr/bin/env python3
"""List and lint the decision register in decisions/.

  scripts/decisions.py                    every decision, one line each
  scripts/decisions.py provisional        decided by bot or human-asked: what close-off walks
  scripts/decisions.py open               open and deferred, with their triggers
  scripts/decisions.py touches <text>     decisions whose touches contains <text>
  scripts/decisions.py trigger <text>     decisions whose revisit_when contains <text>
  scripts/decisions.py by <dev>           decisions ruled by <dev> (human:) or raised in <dev>'s session
  scripts/decisions.py stats              count by decided_by and status, overturn rate per source, provisional count
  scripts/decisions.py brief <session>    one prose line per decision of that session, owner and status spelled out
  scripts/decisions.py brief <text>       the same for decisions whose touches contains <text>
  scripts/decisions.py check              exit 1 on a malformed file or an unfilled skeleton placeholder
                                          (scripts/skeleton.py)

Files are decisions/NNN-<slug>.md with a '# D-NNN: <title>' line; check judges every *.md but README.md, so a
misnamed or non-UTF-8 file is a problem, never skipped. DECISIONS_DIR overrides the folder (tests).
In multi-developer repos (`MULTI_DEV=1` in project.env), human-ruled and confirmed decisions must name the developer(s)
in `human:` (lowercase alphanumeric handles, comma-separated if joint; `none` when open/deferred/bot).
Columns: id, status, decided_by, touches, title.
"""
import os
import pathlib
import re
import sys

from skeleton import placeholder_problems, read_register, register_files

ROOT = pathlib.Path(os.environ.get("PROJECT_ROOT") or pathlib.Path(__file__).resolve().parent.parent)
DIR = pathlib.Path(os.environ.get("DECISIONS_DIR") or ROOT / "decisions")
STATUS = ("open", "decided", "deferred", "confirmed", "overturned")
BY = ("bot", "human-asked", "human-informed", "none")
REQUIRED = ("status", "decided_by", "touches", "revisit_when", "session")
# A trigger is an event (a module lands, a bench exists). A session number is a date in disguise: nobody watches for it.
SESSION_TRIGGER = re.compile(r"\bsession-(?:[a-z0-9]+-)?v?\d+\b", re.I)
HANDLE = re.compile(r"[a-z0-9]+")


NAME = re.compile(r"\d+-.+\.md")


def is_multi_dev():
    val = os.environ.get("MULTI_DEV")
    if val is not None:
        return val.strip() == "1"
    for name in ("project.local.env", "project.env"):
        path = ROOT / name
        if path.is_file():
            for line in path.read_text().splitlines():
                m = re.match(r"^MULTI_DEV=(.*)$", line.strip())
                if m:
                    return m.group(1).strip().strip("'\"") == "1"
    return False


def humans_of(d):
    """List of developer handles named in `human:`, empty when omitted or `none`."""
    raw = (d.get("human") or "").strip()
    if not raw or raw == "none":
        return []
    return [h.strip() for h in raw.split(",") if h.strip()]


def load(path):
    text, unreadable = read_register(path)
    m = re.match(r"---\n(.*?)\n---\n", text, re.S)
    fields = {k: v.strip() for k, v in re.findall(r"^(\w+):[ \t]*(.*)$", m.group(1), re.M)} if m else {}
    title = re.search(r"^# (D-\d+): (.*)$", text, re.M)
    fields["id"], fields["title"] = (title.group(1), title.group(2)) if title else (path.stem, "")
    fields["path"] = path
    fields["frontmatter"] = bool(m)
    fields["unreadable"], fields["text"] = unreadable, text
    return fields


def problems(d, multi_dev=None):
    if multi_dev is None:
        multi_dev = is_multi_dev()
    if d["unreadable"]:
        return [d["unreadable"]]
    if not NAME.fullmatch(d["path"].name):
        return [f"file name {d['path'].name} is not NNN-<slug>.md"]
    if not d["frontmatter"]:
        return ["no --- frontmatter block"]
    out = [f"missing {k}" for k in REQUIRED if not d.get(k)]
    if d.get("status") not in STATUS:
        out.append(f"status {d.get('status')!r} not one of {', '.join(STATUS)}")
    if d.get("decided_by") not in BY:
        out.append(f"decided_by {d.get('decided_by')!r} not one of {', '.join(BY)}")
    if not d["title"]:
        out.append("no '# D-NNN: title' line")
    elif d["id"] != "D-" + d["path"].name.split("-")[0]:
        out.append(f"id {d['id']} does not match file name")
    if d.get("status") == "overturned" and not d.get("replaced_by"):
        out.append("overturned without replaced_by")
    if d.get("status") == "confirmed" and d.get("decided_by") in ("bot", "none"):
        out.append(f"confirmed with decided_by {d.get('decided_by')}: confirmation is the human ruling by name")
    raw_human = d.get("human")
    if raw_human is not None and raw_human != "" and raw_human != "none":
        bad_handles = [h for h in humans_of(d) if not HANDLE.fullmatch(h)]
        if bad_handles or not humans_of(d):
            out.append(f"human {raw_human!r} must be 'none' or lowercase alphanumeric handle(s) separated by commas")
        elif d.get("decided_by") == "bot" and d.get("status") != "confirmed":
            out.append(f"human {raw_human!r} set on a bot decision; leave human: none until a human rules")
    if multi_dev and (d.get("decided_by") in ("human-asked", "human-informed") or d.get("status") == "confirmed"):
        if not humans_of(d):
            out.append("MULTI_DEV=1 requires human: <handle> on human-ruled or confirmed decisions")
    if SESSION_TRIGGER.search(d.get("revisit_when", "")):
        out.append(f"revisit_when names a session ({d['revisit_when']!r}); name the event that should reopen it")
    return out + placeholder_problems(d["text"])


def by_label(d):
    by = d.get("decided_by")
    hs = humans_of(d)
    return f"{by} ({', '.join(hs)})" if hs else by


def show(ds):
    for d in ds:
        print(f"{d['id']}\t{d.get('status')}\t{by_label(d)}\t{d.get('touches')}\t{d['title']}")


def provisional(ds):
    return [d for d in ds if d.get("status") == "decided" and d.get("decided_by") in ("bot", "human-asked")]


def stats(ds):
    cols = STATUS
    print("decided_by\t" + "\t".join(cols) + "\toverturn rate")
    for by in BY:
        row = [sum(1 for d in ds if d.get("decided_by") == by and d.get("status") == c) for c in cols]
        confirmed, overturned = row[cols.index("confirmed")], row[cols.index("overturned")]
        ruled = confirmed + overturned
        rate = f"{overturned}/{ruled} ({100 * overturned // ruled}%)" if ruled else "-"
        print(by + "\t" + "\t".join(map(str, row)) + "\t" + rate)
    print(f"provisional\t{len(provisional(ds))}")
    people = sorted({h for d in ds for h in humans_of(d)})
    if people:
        print("\nhuman\t" + "\t".join(cols))
        for person in people:
            row = [sum(1 for d in ds if person in humans_of(d) and d.get("status") == c) for c in cols]
            print(person + "\t" + "\t".join(map(str, row)))


OWNER = {
    "bot": "a bot call nobody was asked about",
    "human-asked": "the human's answer to a bot question, given before reading the code",
    "human-informed": "the human's call, made with the code or evidence read",
    "none": "nobody has decided it",
}
STATE = {
    "decided": "provisional until the human confirms it by name",
    "confirmed": "confirmed by the human with the code in front of them",
    "overturned": "overturned",
    "deferred": "parked",
    "open": "open",
}


def brief(ds, key):
    for d in ds:
        wanted = d.get("session") == key if key.startswith("session-") else key in d.get("touches", "")
        if not wanted:
            continue
        tail = f", replaced by {d['replaced_by']}" if d.get("replaced_by") else ""
        hs = humans_of(d)
        who = f" ({', '.join(hs)})" if hs else ""
        when = f" Revisit when: {d.get('revisit_when')}." if d.get("status") in ("decided", "deferred", "open") else ""
        print(f"{d['id']}: {d['title']}. Owner: {OWNER.get(d.get('decided_by'), '?')}{who}. "
              f"Status: {STATE.get(d.get('status'), '?')}{tail}.{when}\n")


def check(ds):
    multi = is_multi_dev()
    bad = [(d["path"].name, p) for d in ds for p in problems(d, multi)]
    ids = [d["id"] for d in ds]
    bad += [(i, "duplicate id") for i in sorted({i for i in ids if ids.count(i) > 1})]
    for name, p in bad:
        print(f"{name}: {p}")
    print(f"{len(ds)} decisions, {len(bad)} problems")
    return 1 if bad else 0


def main(args):
    ds = [load(p) for p in register_files(DIR)]
    cmd = args[0] if args else "list"
    if cmd == "list":
        show(ds)
    elif cmd == "provisional":
        show(provisional(ds))
    elif cmd == "open":
        for d in ds:
            if d.get("status") in ("open", "deferred"):
                print(f"{d['id']}\t{d['status']}\t{d.get('revisit_when')}\t{d['title']}")
    elif cmd in ("touches", "trigger") and len(args) == 2:
        key = "touches" if cmd == "touches" else "revisit_when"
        show([d for d in ds if args[1] in d.get(key, "")])
    elif cmd == "by" and len(args) == 2:
        dev = args[1]
        show([d for d in ds if dev in humans_of(d) or d.get("session", "").startswith(f"session-{dev}-v")])
    elif cmd == "stats":
        stats(ds)
    elif cmd == "brief" and len(args) == 2:
        brief(ds, args[1])
    elif cmd == "check":
        return check(ds)
    else:
        print(__doc__)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
