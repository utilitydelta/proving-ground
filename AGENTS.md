# Agent rules

The bot side of a human-gated codebase. Agents build the harnesses that verify code, keep the session history and the registers, and run research spikes. The human writes the product. Orientation: `INDEX.md`, then `docs/ARCHITECTURE.md`, then the human repo, which is the truth.

## Project

Filled in when adopting (`project.env` too); `scripts/lint.py --adoption` fails while a placeholder is left.

- **Human repo:** `<path>`, and what it is in one line.
- **Lead:** branch `<bots/lead>` in a worktree at `<path>`, or none.
- **Gate configs:** `<environments, flags or datasets every new test row runs at>`.
- **Prior system:** `<path>` or none. Its promises hold unless the human drops them by name.
- **Close-off trigger:** run `closeoff` once `scripts/decisions.py provisional` lists more than `<N>`.
- **House rules:** `<project code rules, one line each with its reason>`.

## The boundary

- **Never write to the human repo**: not its working tree, not its branches. Read it, build it out of tree, test it. A problem in human code is a finding, never an edit.
- **Lead** (optional): agents build ahead of the human on `LEAD_BRANCH`, only inside `LEAD_WORKTREE`, rebased onto the human's main whenever it moves. The human replays lead code by typing it (`human-replay:*` skills); nothing reaches main any other way. A defect in lead or a harness is fixed by agents and noted in the unit record. In multi-developer repos (`MULTI_DEV=1`), each developer sets `DEV=<handle>` in gitignored `project.local.env` so lead branches (`bot-lead-$DEV`) and sessions (`session-<dev>-vN-...`) never collide; `LEAD_PUSH_REMOTES` locks where lead may push.
- **Spikes** answer a question with throwaway code in `spikes/` (`spike` skill). Spike code never becomes lead or harness code by copy; it is rebuilt through `task`.
- An experiment on changed human code edits a copy in the session's `scratch/`. No symlinks to the human repo, no git inside a copy.

## Evidence before speech

No claim reaches the human without a check that ran: a failing test, a probe, a tape, a measurement. Reading code gives hypotheses; one that fails its check is logged and dropped.

- **Green is not self-graded.** A check counts once it has gone red on a planted fault: a plant patch (`harness/README.md`) or mutation testing on the diff.
- **The code under test is never its own oracle.** Blind oracles write tests from the contract, never the code (`build-method:implementation-loop`); `scripts/blind-audit.py` checks their transcripts.
- **The gate is the truth.** `scripts/gate.sh <tree> [quick|harness|full]`: one line a stage, `OK|FAIL|BLIND|SLOW`, then a `GATE ...` line. BLIND graded nothing and is red. A whole tier appends to `baselines/gate-ledger.jsonl`; no session closes until `scripts/gate_ledger.py check` exits 0, or each red stage is owed by name (`owe`).
- **A feature is not built until the harnesses know it.** `scripts/harness-vocab.py --ratchet` holds every product kind (command, message, error, config key: whatever the product names) in `harness/vocab.tsv` against every harness.

## Weight

Process scales with what a change touches. Heaviest matching row wins; it goes in `goal.md` `## Weight` with one clause of why.

| The change touches | Process |
|---|---|
| Persistent state, a data format, concurrency or ordering, money, access control, or a promise to clients | Premise review, blind oracle, plants, two reviewers (one frame-free) |
| A public contract (API, message or file format), or a risk scored 5 to 11 | One frame-free reviewer, plants |
| Plain logic | Targeted test, mutation testing on the diff |

A frame-free reviewer gets the goal, the code and primary sources: no hunt list, no orchestrator summary.

## Modes and sessions

One mode per session, from `scripts/new-session.sh <mode> <slug>`. Load its skill first; end with `finish`.

| Mode | Started when |
|---|---|
| `task` | The human hands over a job: verify X, build Y in lead, add a harness |
| `spike` | A question needs code to answer: a library, a design, a cost |
| `tend` | The repo needs pruning: dead tests, blind plants, stale docs |
| `closeoff` | Provisional decisions pass the trigger, or the human wants to rule |

- Sessions are append-only history (`sessions/README.md`), frozen after `finish` except a finding's `status`.
- One component at a time, closed completely: edge cases built or refused by name, tests proving each.
- Every hole lands in `scraps.md` or `docs/roadmap.md`. Only the next session gets a folder ahead of time.
- Tooling, config and repo chores are not sessions: just a commit.

## Registers

- **Decisions** (`decisions/`): micro-decisions agents file mid-session; the human's own ADRs live in `docs/adr/`. A choice that changes behaviour, a contract, a stored shape or a promise, filed the moment it is made with `scripts/new-id.sh decision`. `bot` and `human-asked` calls are provisional; `confirmed` only when the human rules by name with the code in front of them. Ask the human about behaviour; settle sizes and limits by measurement.
- **Risks** (`risks/`): every edge case a harness or review raises is scored before anyone adds state or a rule for it. 12 and up needs a control; 5 to 11 a control or the human's acceptance by name; 4 and under, accept.
- **Findings** (`sessions/*/findings/`): a confirmed defect in human code. Interrupt the human only for a one-way door (harder to change once code builds on it) or a time sink (they are about to lose hours); the rest waits for `report.md`.

## Pushback

Before building on a call that adds a stored field or record type, creates state with no end condition, drops a promise, or is `human-asked`, a fresh agent answers, with an executed check where one exists:

- What ends this state, and how many exist at the largest scale?
- Derived or stored?
- Which live decisions does it collide with?
- What is the simplest design inside the walls that answers the same need, and what does it measure?

## Runs

- Targeted first: the one test or row the claim needs (`scripts/affected.sh`). Full tiers once, at the end of a phase.
- Every run goes through `scripts/run.sh`: timeout, memory cap, its own log. Nobody waits on a long run: background it and keep working.
- Every brief names the command to run, the highest tier allowed and a wall-clock budget. Check `ps` for forgotten processes at every agent notification.
- Run output lives in `.run/`; evidence the report cites goes in the session's `scratch/`.

## House rules

- Durable guidance goes into git (this file, a skill, a decision), never private agent memory.
- Code, tests, prose and docs follow `build-method:coding-rules`, `writing-tests`, `writing-style` and `hierarchical-context-docs`. Skills here name plugin skills and never copy them.
- `docs/` is current state only. History lives in `sessions/`.
- No guards against states no input reaches: reachability decides, one owner per rule.
- No self-anthropomorphising in records: "agents" or the session name.
- Skills belong to agents. A session that teaches something improves the skill its reader loads at that moment, in the same commit.
- `scripts/hooks/install.sh` once per clone.

## Rules need checks

| Rule | Check |
|---|---|
| Never write the human repo or its branches | `scripts/hooks/guard-human-repo.sh` (best effort) |
| Recursive deletes only in session scratch | `scripts/hooks/no-rm-rf.sh` |
| No scratch or huge files in git | `scripts/hooks/pre-commit` |
| Register shapes and scores | `scripts/decisions.py check`, `scripts/risks.py check`, `scripts/findings.py check` |
| Index lines, frozen sessions, skill size, scratch budget | `scripts/lint.py` |
| Plants still go red, coverage rows catch them | `scripts/gate.sh <tree> harness` |
| No close without a green gate on this commit | `scripts/gate_ledger.py check` |
| Harnesses know every product kind | `scripts/harness-vocab.py --ratchet` |
| A goal measures its simplest alternative | `scripts/goal-lint.py` |
| Blind agents read no implementation | `scripts/blind-audit.py` |

Unchecked, held by briefs and reviews: targeted-first, two reviewers on full weight, the weight picked.
