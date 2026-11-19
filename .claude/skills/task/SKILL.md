---
name: task
description: Task mode. Use when the human hands over an explicit job, such as "test X end to end", "fuzz the parser", "add a simulator for the retry path", "build feature Y in lead". Creates the session, picks the weight, runs the implementation loop in this repo or the lead worktree. Findings in human code are reported, never fixed.
---

# Task

Judged on correctness, never pace. No review, plant or gate is cut to finish sooner; a session that runs out of clock says what it owes.

## Start

1. `scripts/new-session.sh task <slug>`. The human's ask goes in `human.md` verbatim and in `goal.md` `## Ask`.
2. `## Acceptance`: commands red today and green when done. Confirm with the human if they are present; otherwise list assumptions at the top.
3. `## Delta`: what exists (`INDEX.md`, `harness/coverage.tsv`, grep). Build only the gap.
4. `## Builds on`: `scripts/decisions.py touches <path>`. A load-bearing provisional decision goes to the human before the build.
5. **Implied parts.** The ask names A; A needs B. List every B. With a prior system, find its version of each and keep it or file the deviation as a decision.
6. `## Weight` from `AGENTS.md`, with one clause of why. It decides which steps below run.
7. `## Harness impact`: every harness the new commands, messages, errors or config touch (`harness/vocab.tsv`), each as extend, exempt (decision id) or planned (roadmap id). Not done while `scripts/harness-vocab.py --ratchet` is red.
8. `## Simplest alternative` (past plain weight): a fresh agent names the simplest design that answers the need and measures it beside the proposal. `scripts/goal-lint.py <goal.md>` refuses the build without it.
9. Full weight: premise review and `AGENTS.md` Pushback before any build.

Rough goal? `build-method:scout` first. A question that needs code to answer is a `spike`, not a task.

## Build

`build-method:implementation-loop` on the session folder. Briefs and reviews saved under `briefs/` and `reviews/`. This repo adds:

- **Blind oracle** (full weight): shared names pinned in both briefs first. `scripts/blind-audit.py <transcript>` on each blind agent before its rows count.
- **Retry, ordering and crash laws** get their simulator and checker before the implementer starts (`harness/README.md` Deterministic simulation).
- **Plants** past plain weight: a patch per law, red before any green counts. Plain logic: mutation testing on the diff.
- A new test file lands with a gate stage and a `coverage.tsv` row in the same commit.
- **Review findings**: a fault scenario becomes a scored risk before it becomes work. A reviewer's "should" with no source goes to a fresh contract agent before anyone builds it.
- **A red** goes to a code-reading triage: wrong law (amend the contract, cite why), code bug (fix), or a question for the human.
- **Drift alarm.** Two loops in a row finding a new class of edge case in one mechanism: stop, take the design question to the human with the simplest alternative measured.
- **One walkthrough test per new component**: its normal life in order, an assert per step. The human's entry point.
- Oracle, simulator, fuzz and e2e work reads `harness/lessons.md` first.
- Every brief names `build-method:coding-rules`, `build-method:writing-tests`, the `## Project` house rules, the command to run, the highest tier and a wall-clock budget.
- A problem in human code is a finding (`scripts/new-id.sh finding`) with its failing test kept here. One-way door or time sink: tell the human now. Otherwise the report.

## Runs

Per edit: the targeted row, then `scripts/gate.sh <tree> quick`. Per phase end, once: `harness` and `full` on a commit, backgrounded through `scripts/run.sh`. An implementer's green is rerun by the orchestrator on the named commit before anyone believes it.

## Lead

Building in lead: commit only on `LEAD_BRANCH` in `LEAD_WORKTREE`, rebased onto the human's main first. Each landed phase gets `units/<id>.md` (`sessions/README.md`); the human replays from it with `human-replay:generate-replay-guide`.

## The human

- Only behaviour and product calls go to the human: what a caller sees, which error wins, what happens on retry. Sizes and limits are measured.
- A design question carries the do-less option and the prior system's way, each with a number, beside at most three variants.
- A one-way call asks for the human's sketch first: "how would you do it?". The recommendation follows.
- A statement reacting to an agent's proposal goes in `human.md` with `(reacting to: ...)`; goals quoting it keep the tag.
- Answers are filed as `human-asked` decisions.

## End

`finish`. `report.md`: what was built, the weight and why, what it proves and cannot, findings, new decision ids with who made each, tests worth promoting into the human repo.
