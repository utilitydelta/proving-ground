#!/usr/bin/env python3
"""The gate ledger: one JSON row per whole-tier run of scripts/gate.sh, and the waivers against it.

  scripts/gate_ledger.py check [--tree-commit <sha>]
        exit 0 only when the newest full row for <sha> and the tooling as it stands is green, or every red, SLOW or
        unjudged stage of it has a later owed row; else exit 1 and one line saying why. <sha> defaults to the tip of
        LEAD_BRANCH in HUMAN_REPO when LEAD_BRANCH is set, else HUMAN_REPO's HEAD (project.env)
  scripts/gate_ledger.py owe [--tree-commit <sha>] --stage <name|'unjudged time'> --reason <text>
        the one waiver; `check` prints an OWED line for each it used. 'unjudged time' covers every stage with no budget
  scripts/gate_ledger.py last [--tier T] [--stages]          the newest gate row
  scripts/gate_ledger.py compare          the newest green full row against the one before: total, stages that grew
  scripts/gate_ledger.py seed-budgets --reason <why> [--rows 1] [--margin 1.5] [--floor 5]
        budget rows for baselines/gate-budgets.tsv on stdout, from the newest green full rows
  scripts/gate_ledger.py digest           the tooling digest and clean|dirty (scripts/gate.sh calls it)
  scripts/gate_ledger.py record ...       append a gate row (scripts/gate.sh calls it)
  Every command takes --ledger <file> (default baselines/gate-ledger.jsonl).

A gate row: v, source "gate", time, host, tier, partial, only, verdict (ok, FAIL, BLIND), seconds,
  tree {path, commit, dirty}, tooling {digest, dirty}, stages [{name, verdict, seconds, cpu_seconds, budget, clock}].
An owed row: v, source "owed", time, host, tree {commit}, stage, reason.
The tooling digest hashes the committed tree of every GATE_TOOLING path (project.env) plus their uncommitted diff, so
any later edit there leaves `check` with no row to read.
"""
import argparse
import fcntl
import hashlib
import json
import math
import os
import socket
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from lint import project_env  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
LEDGER = ROOT / "baselines" / "gate-ledger.jsonl"
UNJUDGED = "unjudged time"
RED = ("FAIL", "BLIND", "SLOW")


def git(*args):
    done = subprocess.run(["git", "-C", str(ROOT), *args], capture_output=True, check=False)
    return done.stdout if done.returncode == 0 else None


def tooling_digest():
    """(16 hex chars, dirty). A path missing at HEAD hashes as absent, so deleting it counts as a change too."""
    paths = project_env(ROOT).get("GATE_TOOLING", "scripts harness baselines/gate-budgets.tsv").split()
    h = hashlib.sha256()
    for p in paths:
        h.update(f"{p}={(git('rev-parse', f'HEAD:{p}') or b'absent').decode().strip()}\n".encode())
    dirty = bool((git("status", "--porcelain", "--", *paths) or b"").strip())
    if dirty:
        h.update(git("diff", "HEAD", "--binary", "--", *paths) or b"")
        for f in sorted((git("ls-files", "-o", "--exclude-standard", "-z", "--", *paths) or b"").split(b"\0")):
            if f:
                h.update(f + b"\0" + (ROOT / f.decode()).read_bytes())
    return h.hexdigest()[:16], dirty


def read(path):
    if not path.exists():
        return []
    with open(path, encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def append(path, row):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a", encoding="utf-8") as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        f.write(json.dumps(row, separators=(",", ":")) + "\n")


def same_commit(a, b):
    return bool(a and b) and min(len(a), len(b)) >= 7 and (a.startswith(b) or b.startswith(a))


def full_rows(rows):
    return [r for r in rows if r.get("source") == "gate" and r["tier"] == "full" and not r["partial"]]


def unjudged(row):
    return [s["name"] for s in row["stages"] if s["budget"] is None]


def summary(row):
    t = row["tree"]
    return (f"{row['time']} {row['host']} {row['tier']}{' partial' if row['partial'] else ''} {row['verdict']} "
            f"{row['seconds']:.2f} s, {len(row['stages'])} stages, tree {t['commit'] or t['path']} {t['dirty']}, "
            f"tooling {row['tooling']['digest']}{' dirty' if row['tooling']['dirty'] else ''}")


def check(rows, commit, digest):
    """(why `commit` is not green or None, the owed rows used, the deciding row)."""
    full = [r for r in full_rows(rows) if same_commit(r["tree"]["commit"], commit) and r["tree"]["dirty"] == "clean"]
    if not full:
        return f"no full gate row for {commit} (a clean tree at that commit)", [], None
    mine = [r for r in full if r["tooling"]["digest"] == digest]
    if not mine:
        return (f"no full gate row for {commit} with the tooling as it stands: {len(full)} graded other tooling "
                f"(GATE_TOOLING changed since {full[-1]['time']})"), [], None
    row = mine[-1]
    owed = [r for r in rows[rows.index(row) + 1:] if r.get("source") == "owed" and same_commit(r["tree"]["commit"], commit)]
    covered = {r["stage"] for r in owed}
    red = [s for s in row["stages"] if s["verdict"] in RED and s["name"] not in covered]
    loose = [] if UNJUDGED in covered else [n for n in unjudged(row) if n not in covered]
    parts = []
    if red:
        parts.append("red: " + ", ".join(f"{s['verdict']} {s['name']}" for s in red))
    if loose:
        parts.append(f"unjudged time on {len(loose)} stages (no budget row): {', '.join(loose)}")
    if parts:
        return f"the newest full gate on {commit} ({row['time']}): {'; '.join(parts)}", [], row
    needed = {s["name"] for s in row["stages"] if s["verdict"] in RED} | set(unjudged(row))
    used = [r for r in owed if r["stage"] in needed or (r["stage"] == UNJUDGED and unjudged(row))]
    return None, used, row


def compare(rows):
    green = [r for r in full_rows(rows) if r["verdict"] == "ok"]
    if len(green) < 2:
        return None, f"{len(green)} green full gate rows; compare needs two"
    now, before = green[-1], green[-2]
    lines = [f"total: {now['seconds']:.2f} s now ({now['time']}), {before['seconds']:.2f} s before "
             f"({before['time']}), {now['seconds'] - before['seconds']:+.2f} s"]
    old = {s["name"]: s for s in before["stages"]}
    grew = []
    for s in now["stages"]:
        o = old.get(s["name"])
        if o is None:
            lines.append(f"new: {s['name']} {s['seconds']:.2f} s")
            continue
        clock = "cpu" if s["cpu_seconds"] is not None and o["cpu_seconds"] is not None else "wall"
        a, b = (o["cpu_seconds"], s["cpu_seconds"]) if clock == "cpu" else (o["seconds"], s["seconds"])
        if b > a:
            grew.append((b - a, f"grew: {s['name']} {a:.2f} -> {b:.2f} s {clock} ({b - a:+.2f})"))
    names = {s["name"] for s in now["stages"]}
    lines += [line for _, line in sorted(grew, reverse=True)]
    lines += [f"gone: {n}" for n in old if n not in names]
    return lines, None


def seed(rows, count, margin, floor):
    """{stage: (budget, clock, measured)} from the newest `count` green full rows, the most each stage took."""
    seen = {}
    for row in [r for r in full_rows(rows) if r["verdict"] == "ok"][-count:]:
        for s in row["stages"]:
            clock, took = ("cpu", s["cpu_seconds"]) if s["cpu_seconds"] is not None else ("wall", s["seconds"])
            if s["name"] not in seen or took > seen[s["name"]][1]:
                seen[s["name"]] = (clock, took)
    return {n: (math.ceil(max(t * margin, t + floor)), c, t) for n, (c, t) in seen.items()}


def stage_rows(path):
    """scripts/gate.sh's per-stage TSV: name, verdict, wall, cpu, budget, clock ('-' for none)."""
    out = []
    for line in Path(path).read_text().splitlines():
        name, verdict, wall, cpu, budget, clock = line.split("\t")
        out.append({"name": name, "verdict": verdict, "seconds": float(wall),
                    "cpu_seconds": None if cpu == "-" else float(cpu),
                    "budget": None if budget == "-" else float(budget), "clock": None if clock == "-" else clock})
    return out


def head_of_tree():
    """The commit `check` and `owe` judge by default: LEAD_BRANCH's tip when lead is on, else HUMAN_REPO's HEAD."""
    env = project_env(ROOT)
    repo = env.get("HUMAN_REPO") or ""
    if not repo:
        return None
    lead = env.get("LEAD_BRANCH") or ""
    rev = f"refs/heads/{lead}^{{commit}}" if lead else "HEAD"
    done = subprocess.run(["git", "-C", str(ROOT / repo), "rev-parse", "--verify", "-q", rev], capture_output=True,
                          text=True, check=False)
    return done.stdout.strip() if done.returncode == 0 else None


def stamp():
    return time.strftime("%Y-%m-%dT%H:%M:%S%z")


def main(argv):
    ap = argparse.ArgumentParser(description="gate ledger: check, owe, last, compare, seed-budgets")
    ap.add_argument("--ledger", type=Path, default=LEDGER)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("check")
    p.add_argument("--tree-commit")
    p = sub.add_parser("owe")
    p.add_argument("--tree-commit")
    p.add_argument("--stage", required=True)
    p.add_argument("--reason", required=True)
    p = sub.add_parser("last")
    p.add_argument("--tier")
    p.add_argument("--stages", action="store_true")
    sub.add_parser("compare")
    p = sub.add_parser("seed-budgets")
    p.add_argument("--reason", required=True)
    p.add_argument("--rows", type=int, default=1)
    p.add_argument("--margin", type=float, default=1.5)
    p.add_argument("--floor", type=float, default=5.0)
    sub.add_parser("digest")
    p = sub.add_parser("record")
    for flag in ("tier", "verdict", "seconds", "stages", "tree-path", "tree-commit", "tree-dirty", "tooling"):
        p.add_argument(f"--{flag}", required=True)
    p.add_argument("--tooling-dirty", action="store_true")
    p.add_argument("--only")
    args = ap.parse_args(argv)
    rows = read(args.ledger)

    if args.cmd in ("check", "owe"):
        args.tree_commit = args.tree_commit or head_of_tree()
        if not args.tree_commit:
            print("gate-ledger: no --tree-commit, and no LEAD_BRANCH tip or HEAD in HUMAN_REPO", file=sys.stderr)
            return 2
    if args.cmd == "check":
        why, used, row = check(rows, args.tree_commit, tooling_digest()[0])
        if why:
            print(f"gate-ledger: not green: {why}")
            return 1
        for r in used:
            print(f"OWED {r['stage']}: {r['reason']} ({r['time']})")
        print(f"gate-ledger: {'green but for what is owed' if used else 'green'}: {summary(row)}")
        return 0
    if args.cmd == "owe":
        if not args.reason.strip():
            print("gate-ledger: an owed row needs its reason", file=sys.stderr)
            return 2
        append(args.ledger, {"v": 1, "source": "owed", "time": stamp(), "host": socket.gethostname(),
                             "tree": {"commit": args.tree_commit}, "stage": args.stage, "reason": args.reason})
        print(f"gate-ledger: owed: {args.stage} on {args.tree_commit}: {args.reason}")
        return 0
    if args.cmd == "last":
        found = [r for r in rows if r.get("source") == "gate" and args.tier in (None, r["tier"])]
        if not found:
            print("gate-ledger: no gate row", file=sys.stderr)
            return 1
        print(summary(found[-1]))
        for s in found[-1]["stages"] if args.stages else []:
            cpu = "-" if s["cpu_seconds"] is None else f"{s['cpu_seconds']:.2f}"
            budget = "unjudged" if s["budget"] is None else f"budget {s['budget']:g} {s['clock']}"
            print(f"{s['verdict']} {s['name']} {s['seconds']:.2f}s cpu {cpu}s {budget}")
        return 0
    if args.cmd == "compare":
        lines, why = compare(rows)
        print("\n".join(lines) if lines else f"gate-ledger: {why}")
        return 0 if lines else 1
    if args.cmd == "seed-budgets":
        seeded = seed(rows, args.rows, args.margin, args.floor)
        if not seeded:
            print("gate-ledger: no green full row to seed from", file=sys.stderr)
            return 1
        for name, (budget, clock, took) in seeded.items():
            print(f"{name}\t*\t{budget}\t{clock}\t{args.reason} (measured {took:.2f} s {clock})\t{time.strftime('%Y-%m-%d')}")
        return 0
    if args.cmd == "digest":
        digest, dirty = tooling_digest()
        print(digest, "dirty" if dirty else "clean")
        return 0
    stages = stage_rows(args.stages)
    append(args.ledger, {"v": 1, "source": "gate", "time": stamp(), "host": socket.gethostname(), "tier": args.tier,
                         "partial": args.only is not None, "only": args.only, "verdict": args.verdict,
                         "seconds": float(args.seconds),
                         "tree": {"path": args.tree_path, "commit": args.tree_commit or None, "dirty": args.tree_dirty},
                         "tooling": {"digest": args.tooling, "dirty": args.tooling_dirty}, "stages": stages})
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
