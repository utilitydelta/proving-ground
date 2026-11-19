# Index

Maintained by agents; Tend rebuilds it from the tree. Every agent reads this first, so it stays small: detail goes in the linked doc.

## Coverage

`harness/coverage.tsv` maps human-repo paths to checks, with tier, measured budget, tags and the plant each row must catch (`harness/README.md`). `scripts/affected.sh [base] [--run]` prints or runs the rows a diff touches. `harness/vocab.tsv` holds the product's vocabulary against every harness.

## Gate

Per-stage budgets: `baselines/gate-budgets.tsv`. Every whole-tier run: `baselines/gate-ledger.jsonl` (`scripts/gate_ledger.py last`, `compare`). Tier totals, measured on this machine:

| Tier | Command | Budget | Measured | Date |
|---|---|---|---|---|
| quick | `scripts/gate.sh <tree> quick` | | | |
| harness | `scripts/gate.sh <tree> harness` | | | |
| full | `scripts/gate.sh <tree> full` | | | |
| tooling | `scripts/check-tooling.sh quick` | | | |

## Sessions

One line each, under 150 characters (`scripts/lint.py`): `session-vN-<mode>-<slug>: outcome`.

## Precision

How often each kind of call holds up, pasted with its date at each Tend and close-off: `scripts/decisions.py stats` (overturn rate by `decided_by`), `scripts/findings.py stats` (findings by class and status).
