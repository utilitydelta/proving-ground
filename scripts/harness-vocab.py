#!/usr/bin/env python3
"""Hold every harness to the product's vocabulary: a kind the product names and a harness does not is red.

  scripts/harness-vocab.py                  one line per harness, then its EXEMPT, PLANNED and MISSING cells; exit 1
                                            on any MISSING cell or STALE row
  scripts/harness-vocab.py --all            also print the COVERED cells, with the file:line that covers each
  scripts/harness-vocab.py --vocab          print the extracted vocabulary and stop
  scripts/harness-vocab.py --ratchet        exit 1 on any MISSING or PLANNED cell the baseline does not list, or a
                                            baseline line that is no longer one of them (STALE: shrink it)
  scripts/harness-vocab.py --write-baseline rewrite the baseline from today's MISSING and PLANNED cells
  --tree DIR      the product tree the vocabulary comes from (default HUMAN_REPO; the gate passes "$TREE")
  --registry F    default harness/vocab.tsv; --baseline F default harness/vocab.baseline; --root DIR, where harness
                  paths resolve, default this repo

The vocabulary comes from the product source at run time, never from a list kept here: each `set` row names files in
the tree and a regex whose group 1 holds names (split on non-word characters, so `A | B | C` gives three). A cell is
(harness, set::name). It is covered when a harness file names it on a line that is not a comment, through the set's
match template (default a whole word), or when an `alias` regex matches such a line. A .patch or .diff file never
counts: a plant breaks the subject, it checks nothing. Comments dropped per extension: `#` lines and tails after
whitespace, `//` and `/* */`, `--`; Python docstrings too.

Registry rows (tab separated, `#` comments):
  set      <name>     <glob under the tree>   <regex, group 1 = names>   [match template, {name} = the escaped name]
  harness  <name>     <globs under --root, comma separated>   <set names, comma separated>
  alias    <harness>  <set::name>   <regex a harness line must match>
  exempt   <harness>  <set::name | set::*>   <decision id or no-decision>   <reason a reader can verify>
  planned  <harness>  <set::name>   <roadmap id>   <the scenario owed and how the harness provokes it>

An exempt or planned row naming one cell wins over the grep: it says the harness does not drive the kind even where a
line names it. A wildcard exempt fills only cells nothing covers. A planned wildcard is refused: it would file a kind
the product adds later under a reason written before it existed. "Nobody built it" is planned, never exempt.

STALE, each red: a malformed row; a set whose glob finds no file or whose regex finds no name; a harness glob with no
file; a row naming a harness, set or name that is gone, or a set its harness does not carry; two waivers for one
cell; an alias regex that matches an empty line or no harness line.

Exit 0 green, 1 red, 2 usage or nothing to grade (no set or harness row): the gate stage runs with -b.
"""
import argparse
import glob
import os
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
HASH = {".py", ".sh", ".bash", ".rb", ".pl", ".toml", ".yaml", ".yml", ".r", ".ex", ".exs", ".cfg", ".ini", ""}
SLASH = {".rs", ".c", ".h", ".cc", ".cpp", ".hpp", ".cs", ".java", ".kt", ".go", ".js", ".mjs", ".ts", ".tsx",
         ".jsx", ".swift", ".scala", ".zig", ".dart", ".fs"}
DASH = {".sql", ".lua", ".hs", ".adb", ".ads"}
PLANTS = {".patch", ".diff"}
SHAPES = {"set": (4, 5), "harness": (4, 4), "alias": (4, 4), "exempt": (5, 5), "planned": (5, 5)}


def human_repo():
    if os.environ.get("HUMAN_REPO"):
        return os.environ["HUMAN_REPO"]
    env = ROOT / "project.env"
    for line in env.read_text().splitlines() if env.is_file() else []:
        if line.startswith("HUMAN_REPO="):
            return str(ROOT / os.path.expanduser(line.split("=", 1)[1].strip().strip("\"'")))
    return ""


def code_lines(path):
    """(line number, text) for each line of path that is code, comments stripped."""
    ext = path.suffix.lower()
    if ext in PLANTS:
        return []
    out, block = [], None
    for n, line in enumerate(path.read_text(errors="replace").splitlines(), 1):
        if block:
            if block in line:
                line, block = line.split(block, 1)[1], None
            else:
                continue
        if ext == ".py":
            for quote in ('"""', "'''"):
                while quote in line:
                    head, rest = line.split(quote, 1)
                    if quote in rest:
                        line = head + rest.split(quote, 1)[1]
                    else:
                        line, block = head, quote
        if ext in SLASH:
            line = re.sub(r"/\*.*?\*/", "", line)
            if "/*" in line:
                line, block = line.split("/*", 1)[0], "*/"
            line = re.sub(r"(^|\s)//.*", "", line)
        elif ext in HASH:
            line = re.sub(r"(^|\s)#.*", "", line)
        elif ext in DASH:
            line = re.sub(r"(^|\s)--.*", "", line)
        if line.strip():
            out.append((n, line))
    return out


def expand(base, globs):
    files = set()
    for g in globs:
        files |= {pathlib.Path(p) for p in glob.glob(str(base / g), recursive=True) if os.path.isfile(p)}
    return sorted(files)


def load(registry, tree, root):
    """Registry rows checked against the tree and the harness files: (vocab, harnesses, waivers, aliases, stale)."""
    vocab, harnesses, waivers, aliases, stale = {}, {}, {}, {}, []
    rows = []
    for n, line in enumerate(registry.read_text().splitlines(), 1):
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        cols = line.split("\t")
        lo, hi = SHAPES.get(cols[0], (0, -1))
        if not lo <= len(cols) <= hi:
            stale.append(f"{registry.name}:{n}: {cols[0]!r} row with {len(cols)} columns (see the header)")
            continue
        rows.append((n, cols))
    for n, cols in rows:
        if cols[0] == "set":
            template = cols[4] if len(cols) == 5 else r"\b{name}\b"
            files = expand(tree, [cols[2]])
            names = set()
            for f in files:
                for m in re.finditer(cols[3], f.read_text(errors="replace"), re.M):
                    names |= {w for w in re.split(r"\W+", m.group(1)) if w}
            if not names:
                stale.append(f"{registry.name}:{n}: set {cols[1]} finds no name in {cols[2]} under {tree}")
            vocab[cols[1]] = (sorted(names), template)
        elif cols[0] == "harness":
            sets = [s for s in cols[3].split(",") if s]
            files = expand(root, cols[2].split(","))
            for s in sets:
                if s not in vocab:
                    stale.append(f"{registry.name}:{n}: harness {cols[1]} carries unknown set {s}")
            if not files:
                stale.append(f"{registry.name}:{n}: harness {cols[1]} paths {cols[2]} hold no file")
            lines = [(f.relative_to(root), ln, text) for f in files for ln, text in code_lines(f)]
            harnesses[cols[1]] = ([s for s in sets if s in vocab], lines)
    for n, cols in rows:
        if cols[0] in ("set", "harness"):
            continue
        where = f"{registry.name}:{n}"
        harness, cell = cols[1], cols[2]
        s, _, name = cell.partition("::")
        if harness not in harnesses:
            stale.append(f"{where}: no harness {harness}")
        elif s not in harnesses[harness][0]:
            stale.append(f"{where}: harness {harness} does not carry set {s}")
        elif name != "*" and name not in vocab[s][0]:
            stale.append(f"{where}: {cell} is not in the vocabulary (gone from the product?)")
        elif cols[0] == "alias":
            if name == "*" or re.search(cols[3], ""):
                stale.append(f"{where}: an alias names one cell and its regex must not match an empty line")
            elif (harness, cell) in aliases:
                stale.append(f"{where}: second alias for {harness} {cell}")
            else:
                aliases[(harness, cell)] = re.compile(cols[3])
        elif cols[0] == "planned" and name == "*":
            stale.append(f"{where}: a planned row names one cell, never a wildcard")
        elif (harness, cell) in waivers:
            stale.append(f"{where}: second waiver for {harness} {cell}")
        else:
            waivers[(harness, cell)] = (cols[0].upper(), cols[3])
    return vocab, harnesses, waivers, aliases, stale


def grade(vocab, harnesses, waivers, aliases, stale):
    """One (harness, cell, state, detail) per cell; an alias that covers nothing joins stale."""
    cells = []
    for harness, (sets, lines) in harnesses.items():
        for s in sets:
            names, template = vocab[s]
            for name in names:
                cell = f"{s}::{name}"
                alias = aliases.get((harness, cell))
                word = re.compile(template.replace("{name}", re.escape(name)))
                hit = next((f"{p}:{ln}" for p, ln, text in lines if word.search(text)), None)
                by_alias = next((f"{p}:{ln} (alias)" for p, ln, text in lines if alias and alias.search(text)), None)
                if alias and not by_alias:
                    stale.append(f"alias {harness} {cell}: its regex matches no code line of the harness")
                if (harness, cell) in waivers:
                    cells.append((harness, cell, *waivers[(harness, cell)]))
                elif hit or by_alias:
                    cells.append((harness, cell, "COVERED", hit or by_alias))
                elif (harness, f"{s}::*") in waivers:
                    cells.append((harness, cell, *waivers[(harness, f"{s}::*")]))
                else:
                    cells.append((harness, cell, "MISSING", ""))
    return cells


def main(argv):
    ap = argparse.ArgumentParser(usage="scripts/harness-vocab.py [--all|--vocab] [--ratchet|--write-baseline] "
                                       "[--tree DIR] [--registry F] [--baseline F] [--root DIR]")
    for flag in ("--all", "--vocab", "--ratchet", "--write-baseline"):
        ap.add_argument(flag, action="store_true")
    ap.add_argument("--tree", default=None)
    ap.add_argument("--registry", default=str(ROOT / "harness" / "vocab.tsv"))
    ap.add_argument("--baseline", default=str(ROOT / "harness" / "vocab.baseline"))
    ap.add_argument("--root", default=str(ROOT))
    args = ap.parse_args(argv)
    tree, registry = pathlib.Path(args.tree or human_repo()), pathlib.Path(args.registry)
    if not tree.is_dir() or not registry.is_file():
        print(f"harness-vocab: need a tree ({tree}) and a registry ({registry})", file=sys.stderr)
        return 2
    vocab, harnesses, waivers, aliases, stale = load(registry, tree, pathlib.Path(args.root))
    if not vocab or not harnesses:
        print(f"harness-vocab: {registry} declares no set or no harness: nothing to grade", file=sys.stderr)
        return 2
    if args.vocab:
        for s, (names, _) in vocab.items():
            print(f"{s}\t{' '.join(names)}")
        return 0
    cells = grade(vocab, harnesses, waivers, aliases, stale)
    debt = sorted(f"{h}\t{c}" for h, c, state, _ in cells if state in ("MISSING", "PLANNED"))
    baseline = pathlib.Path(args.baseline)
    if args.write_baseline:
        baseline.write_text("# MISSING and PLANNED cells --ratchet tolerates, written by scripts/harness-vocab.py "
                            "--write-baseline. Debt, not exemptions: it only shrinks.\n"
                            + "".join(d + "\n" for d in debt))
        print(f"harness-vocab: wrote {len(debt)} cell(s) to {baseline}")
        return 0
    owed = []
    if args.ratchet:
        listed = {line for line in (baseline.read_text().splitlines() if baseline.is_file() else [])
                  if line.strip() and not line.startswith("#")}
        owed = [d for d in debt if d not in listed]
        stale += [f"{baseline.name}: {line} is no longer MISSING or PLANNED; rewrite with --write-baseline"
                  for line in sorted(listed - set(debt))]
    for harness in harnesses:
        mine = [c for c in cells if c[0] == harness]
        counts = {k: sum(1 for c in mine if c[2] == k) for k in ("COVERED", "EXEMPT", "PLANNED", "MISSING")}
        print(f"harness {harness}: {len(mine)} cells, " + ", ".join(f"{v} {k.lower()}" for k, v in counts.items()))
        for _, cell, state, detail in mine:
            if state != "COVERED" or args.all:
                print(f"  {state} {harness} {cell} {detail}".rstrip())
    for d in owed:
        print("OVER-BASELINE " + d.replace("\t", " "))
    for s in stale:
        print(f"STALE {s}")
    missing = sum(1 for c in cells if c[2] == "MISSING")
    red = stale or (owed if args.ratchet else missing)
    planned = sum(1 for c in cells if c[2] == "PLANNED")
    print(f"harness-vocab: {len(cells)} cells, {missing} missing, {planned} planned, {len(stale)} stale"
          + (f", {len(owed)} over the baseline" if args.ratchet else "") + (": red" if red else ": green"))
    return 1 if red else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
