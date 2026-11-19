#!/usr/bin/env python3
"""Refuse a goal that commits to a mechanism without the simplest alternative measured beside it, or that passes off
the human's reaction to an agent proposal as the human's own design.

  scripts/goal-lint.py sessions/<session>/goal.md      exit 0 ok, 1 refused (one reason per line), 2 usage

Weight: `## Weight` must name a row (AGENTS.md Weight). A plain-logic goal (first word `plain` or `light`) needs no
alternative; any other weight, named or not, does.

Simplest alternative (full and middle weight): a `## Simplest alternative` section names the simplest design inside
the walls (an existing structure, a bounded cache, the prior system's own answer), carries a measured number outside
backticks, and points at the file or command that measured it: a path or file name in backticks.

Reactions (every weight): human.md records a statement that reacts to an agent's proposal with
`(reacting to: <proposal, session>)`. A goal line quoting such a statement carries the tag too, and a goal line that
tags a quote finds it tagged in human.md. A tagged quote is consent to a proposal, never the human's own design.
"""
import re
import sys
from pathlib import Path

TAG = re.compile(r"\(reacting to:\s*[^)\s][^)]*\)")
QUOTE = re.compile(r'"([^"]{20,})"')
QUOTE_KEY = 40
NUMBER = re.compile(r"\d")
BACKTICKED = re.compile(r"`([^`\n]+)`")
EVIDENCE = re.compile(r"/|\.[A-Za-z][A-Za-z0-9]{0,4}\b")
PLAIN_WEIGHT = re.compile(r"^\W*(plain|light)\b", re.I)


def section(text, heading):
    """Body under `## heading` up to the next `## `, stripped; None when the heading is absent."""
    m = re.search(rf"^## {re.escape(heading)}[ \t]*$(.*?)(?=^## |\Z)", text, re.M | re.S)
    return m.group(1).strip() if m else None


def key(quote):
    return " ".join(quote.split())[:QUOTE_KEY]


def weight_problems(text):
    """(problems, alternative required)."""
    weight = section(text, "Weight")
    if not weight:
        return ["`## Weight` is missing or empty: pick the AGENTS.md Weight row and one clause of why"], True
    return [], not PLAIN_WEIGHT.match(weight)


def alternative_problems(text):
    alt = section(text, "Simplest alternative")
    if alt is None:
        return ["no `## Simplest alternative` section: name the simplest design inside the walls and measure it"]
    out = []
    if not NUMBER.search(BACKTICKED.sub("", alt)):
        out.append("`## Simplest alternative` carries no measured number")
    if not any(EVIDENCE.search(span) for span in BACKTICKED.findall(alt)):
        out.append("`## Simplest alternative` names no file or command (in backticks) that measured it")
    return out


def reaction_problems(goal_text, human_text):
    tagged = {key(q) for line in human_text.splitlines() if TAG.search(line) for q in QUOTE.findall(line)}
    out = []
    for n, line in enumerate(goal_text.splitlines(), 1):
        for quote in QUOTE.findall(line):
            k = key(quote)
            if k in tagged and not TAG.search(line):
                out.append(f"goal.md:{n} quotes a reaction to an agent proposal without `(reacting to: ...)`: {k}")
            elif k not in tagged and TAG.search(line):
                out.append(f"goal.md:{n} tags a reaction human.md does not record with `(reacting to: ...)`: {k}")
    return out


def lint(goal):
    text = goal.read_text(encoding="utf-8")
    human = goal.parent / "human.md"
    human_text = human.read_text(encoding="utf-8") if human.is_file() else ""
    problems, needs_alternative = weight_problems(text)
    if needs_alternative:
        problems += alternative_problems(text)
    return problems + reaction_problems(text, human_text)


def main(args):
    if len(args) != 1:
        print(__doc__, file=sys.stderr)
        return 2
    goal = Path(args[0])
    if not goal.is_file():
        print(f"goal-lint: {goal} is not a file", file=sys.stderr)
        return 2
    problems = lint(goal)
    for p in problems:
        print(f"goal-lint: {p}")
    print(f"goal-lint: refused ({len(problems)})" if problems else "goal-lint: ok")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
