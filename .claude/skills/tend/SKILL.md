---
name: tend
description: Tend mode. Use when the human asks for cleanup, pruning, culling, refresh or gardening of this repo. Removes stale, dead and slow tests and harnesses, re-measures budgets, re-applies plants, clears scratch, prunes docs and skills, audits the human's intent against what got built.
---

# Tend

This repo rots by accumulation. Tend deletes. A run that removes nothing says why.

## Start

`scripts/new-session.sh tend <date>`. Record the human repo HEAD and lead's.

## Passes

In order. Log each removal with its reason before making it. Heavy runs through `scripts/run.sh`, one at a time.

1. **Broken.** `scripts/gate.sh <tree> harness` against the human tree and lead. Red because the human changed behaviour on purpose: update the test, the human code is the spec. Red because the human code is wrong: a finding. BLIND stages get fixed or the harness goes.
2. **Plants.** `scripts/plants.sh <tree> <plants-dir>` over every plants dir. BLIND or FAIL: fix the plant or the check.
3. **Dead tests.** Mutation testing with bot tests as the test command, on files changed since the last Tend, only on a fresh copy under `.run/tmp/`: mutation tools rewrite files. A test that kills no mutant proves nothing: delete it or sharpen it.
4. **Orphans and duplicates.** A harness with no gate stage or no user: a stage, or delete it. Tests for code that no longer exists: delete. Two tests proving one thing at one layer: keep the faster. Finished spikes whose answer is filed: delete the code, keep the README.
5. **Budgets.** Two full gates on a quiet machine, `scripts/gate_ledger.py seed-budgets --rows 2`, diff against `baselines/gate-budgets.tsv`; tighten rows more than twice the measured time. `scripts/affected.sh --measure --all` for row budgets. Tier totals into `INDEX.md`.
6. **Vocabulary.** `scripts/harness-vocab.py --all`: spot-check covered cells actually drive the kind; shrink `harness/vocab.baseline`.
7. **Scratch and run output.** `scripts/clean-tmp.sh`, then finished sessions' scratch past budget, one literal command per folder.
8. **Docs.** Walk `docs/` per `build-method:hierarchical-context-docs`. A read-only agent hunts doc claims the register does not back; the commonest is "the human chose" over a provisional call.
9. **Intent audit.** Every `human.md` line since the last Tend: built (where), queued, decided (id), unruled, or lost. Lost ones go to the roadmap and the report.
10. **Skills.** Findings marked `noise` or `rejected` since the last Tend rewrite the brief that produced them. Prune skills and `harness/lessons.md` to rules; merge before adding.
11. **Index.** `harness/coverage.tsv` rebuilt from the tree, every row with a `$TREE` command, a measured budget and a proven plant. `scripts/decisions.py stats` and `scripts/findings.py stats`, dated, into `INDEX.md` `## Precision`.

## End

`finish`. `report.md` lists removed, rewritten and refreshed items with one-line reasons and the intent audit's lost lines.
