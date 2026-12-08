# Sessions

Append-only history. One folder per session, `session-vN-<mode>-<slug>/` (or `session-<dev>-vN-<mode>-<slug>/` when `DEV` is set in `project.local.env`), made by `scripts/new-session.sh <mode> <slug>`, frozen after `finish`.

## Files

| File | Holds |
|---|---|
| `goal.md` | `## Ask`, `## Weight` (the `AGENTS.md` row and why), `## Acceptance` (checks red today, green when done), `## Delta` against existing coverage, `## Builds on` (provisional decisions it rests on), `## Harness impact`, and for task goals past plain weight `## Simplest alternative`, measured (`scripts/goal-lint.py`) |
| `log.md` | Timestamped from `date`, append-only: hypotheses, proofs, kills, decisions taken |
| `human.md` | The human's statements of intent, verbatim, one line each. A statement reacting to an agent's proposal carries `(reacting to: <proposal, session>)`: consent to a proposal, not the human's design |
| `report.md` | What the human reads. Gate line and owed stages first. Short |
| `scraps.md` | Every hole, defer and leftover, one line each with its owner |
| `findings/NNN-<slug>.md` | One per confirmed finding |
| `units/<id>.md` | One per unit built in lead (below) |
| `briefs/`, `reviews/` | Every subagent brief and review, as files |
| `scratch/` | Gitignored. Evidence the agent keeps: cited tapes, an edited copy of human code |

## Findings

`scripts/new-id.sh finding <slug> <session-dir>`; `scripts/findings.py check` lints them.

```markdown
---
class: one-way-door | time-sink | regression | two-way-door
status: open | adopted | rejected | noise
touches: <path::Symbol in the human repo>
evidence: <one command that reproduces it from this repo>
---
<Claim in one sentence. Evidence output. What the human might do about it.>
```

`status` and `adopted_in: <sha>` are the only fields written after `finish`.

## Unit records

One per unit built in lead. The human replays from these; a diff alone loses every "chose X over Y because".

- `## Contract`: public surface, invariants with decision ids, named refusals, the walkthrough test.
- `## Decisions`: every decision filed or leaned on, the alternative and why not.
- `## Commits`: lead base and head, the tests that pin it.
- `## Review`: findings and what happened to each.
- `## Changed by`: appended by later units.
