---
name: closeoff
description: Close-off mode. Use when the human asks to close off, recap or walk the provisional decisions, rule on open findings, drain the decision backlog, or when scripts/decisions.py provisional passes the trigger in AGENTS.md. Recaps each decision with its code and evidence, collects the human's ruling by name, writes it into the register.
---

# Close-off

Agents file micro-decisions as they build. Each stays provisional until the human rules with the code in front of them. Typing past a line confirms nothing; silence confirms nothing.

## Prepare

1. `scripts/new-session.sh closeoff <slug>`.
2. Agenda: `scripts/decisions.py provisional` and `open`, the most leaned-on first (count the decisions, goals and unit records citing each). Open findings (`status: open` under `sessions/*/findings/`) go after.
3. Re-check each item against the register and the code right before presenting: drop what was already ruled.
4. Questions the human raised in a report go at the top.

## Deliver

One item at a time, short:

1. The rule in one plain sentence, who made it, what breaks without it.
2. Where it lives: `file:line` in the human repo or lead, or "not built".
3. The proposal with its evidence command: confirm, overturn (name the replacement), defer (name the trigger) or reopen.

Findings: the claim, the evidence output, and the proposed status: `adopted`, `rejected` or `noise`.

## Collect

- Each ruling is a History line with date, session and the human's words when they gave reasons. Set `status`; `replaced_by` on an overturn.
- A changed decision becomes a new one, `decided_by: human-informed`, `status: confirmed`; the old one is overturned.
- An overturn lists in `report.md` every doc, harness and skill carrying the old concept (grep its wording). Purge docs, harnesses and skills now; lead code becomes a roadmap line.
- An architectural ruling the human wants kept: they write an ADR in `docs/adr/`; the History line points at it.
- Findings: write `status`. A pattern of `noise` or `rejected` rewrites the skill or brief that produced them.
- `scripts/decisions.py stats` before and after into `report.md`. A rising overturn rate for `bot` calls is the case for a lower trigger in `AGENTS.md`; propose it.
- What the human leaves open stays on the agenda with the reason.

`finish`.
