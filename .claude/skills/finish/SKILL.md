---
name: finish
description: Finish a session. Use at the end of every session in any mode, or when the human says finish up, wrap up or close out. Cleans the tree, runs the gate, makes docs and skills current for the next agent, keeps the report short, fights slop, passes lint, adds the INDEX line, commits and pushes.
---

# Finish

The next agent arrives cold and reads the repo, not this session. Leave it the current state, short and true. A session that only adds is not finished.

Load `build-method:writing-style` and `build-method:hierarchical-context-docs` first.

## 1. Clean the tree

- `git status --short`: every file kept with a reason, moved or deleted. No loose notes at the root.
- `git config core.hooksPath` says `scripts/hooks`; if not, `scripts/hooks/install.sh`.
- Throwaway tests outside `scratch/` are deleted or promoted with a name that says what they prove.
- Processes and containers the session started: stop them. Then `scripts/clean-tmp.sh --all`.
- Scratch over budget (`scripts/lint.py` says): clear finished sessions' scratch, one literal `rm -rf sessions/<session>/scratch/<dir>` each.
- The human repo is untouched: `git -C <human repo> status` and its branch list show only the human's own work. Lead commits sit on `LEAD_BRANCH` only.

## 2. Gate

The gate grades bot code at HEAD, so commit locally first; step 7 amends and pushes.

- `scripts/gate.sh <tree> full` when the session changed a harness or lead; `quick` otherwise. Spikes that touched only `spikes/`: lint.
- `scripts/changed-tooling.sh <session base>` says tooling changed: `scripts/check-tooling.sh quick`.
- Only `GATE OK (full: ...` is a pass. Then `scripts/gate_ledger.py check` exits 0, or each red or unjudged stage is owed: `scripts/gate_ledger.py owe --stage <name> --reason <text>`. Every `OWED` line goes in the first lines of `report.md`.
- `scripts/gate_ledger.py compare` in the report. A stage that needs more time gets its budget raised in the commit, with the reason.

BLIND graded nothing and is red. Red is reported red.

## 3. Docs: current state only

For each doc the session touched (`docs/`, `INDEX.md`, `AGENTS.md` `## Project`, `harness/README.md`):

- What is true now and why, once. Cut session narrative, anything the code says, anything no longer true.
- Each overturned decision's concept is purged now.
- `docs/ARCHITECTURE.md` links every doc that exists and nothing that does not.

Read `git diff docs/ INDEX.md .claude/ harness/` once more: would the next agent miss each added line? If not, cut it.

## 4. Skills and lessons

A lesson the session paid for goes where its reader looks at the moment of the mistake: a harness trap into `harness/lessons.md`, a mode step into that mode's skill. One rule, one clause of evidence. Remove rules the session proved wrong. `scripts/lint.py` caps skill size.

## 5. Report and session files

- `report.md`: outcome first, then the gate's final line, its commit and every owed stage. Then what it proves and cannot, findings, new decision ids with who made each, what the human needs to rule on. Tables over paragraphs. No process story.
- `scraps.md`: every hole and defer with its owner. `human.md`: statements of intent only.
- Every real choice has a decision. For each one filed or changed, `scripts/decisions.py touches <symbol>`: the new file says whether it supersedes, conflicts or composes.

## 6. Slop check and lint

```
grep -n -P "\x{2014}|key insight|it's worth noting|comprehensive|robust|seamless|delve|leverag|in order to" <files>
```

Plus hedges, numbers with no command behind them, TODOs without an owner. Then `scripts/lint.py`, `scripts/decisions.py check`, `scripts/risks.py check`, `scripts/findings.py check`. Task sessions: `scripts/goal-lint.py sessions/<session>/goal.md`, and each blind agent's `scripts/blind-audit.py` output in `log.md`.

## 7. Commit and push

`INDEX.md` `## Sessions` line: `session-vN-<mode>-<slug>: outcome`, under 150 characters. One commit for the session. Push with `scripts/push.sh`. Tell the human the commit and what they need to decide.
