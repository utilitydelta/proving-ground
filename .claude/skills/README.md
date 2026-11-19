# Skills

Agents own these. Every session loads one mode skill first and ends with `finish`. `.agents/skills/` links here for Codex.

| Skill | Started when | Does |
|---|---|---|
| `task` | The human hands over a job | Session, weight, implementation loop, plants, reviews |
| `spike` | A question needs code to answer | Least code in `spikes/`, one-paragraph answer, decisions filed |
| `tend` | The repo needs pruning | Deletes dead tests and docs, re-measures budgets, runs plants, audits intent |
| `closeoff` | Provisional decisions pass the trigger | Recap with code, ruling by name, History lines, finding verdicts |
| `finish` | End of every session | Clean tree, gate, current docs, INDEX line, commit, push |

Plugin skills are named by full name and never copied: `build-method:*` for code, tests, prose, docs and the implementation loop; `human-replay:*` for replay guides, diagrams and podcasts.
