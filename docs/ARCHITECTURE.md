# Architecture

Current state of the bot side. This page names each part in a line and links down; history lives in `sessions/`. Written per `build-method:hierarchical-context-docs`.

## Is / is not

- Is: harnesses that verify the product, the registers, session records, spikes.
- Is not: the product. Nothing here ships or is written into the human repo.

## Invariants

- Harness code loads the product from `$TREE` at run time, never a fixed path (`harness/README.md`). The gate sets `TREE` to a snapshot; plants to planted copies; `scripts/affected.sh` to the live tree.
- The gate never grades a live tree: bot code from `git archive HEAD`, the product with its uncommitted edits, and each verdict names the commit it judged.
- Build and run output never land in the human repo or in git: `.run/` holds them.
- Every claim to the human is backed by a command in this repo.

## Parts

| Part | Where | State |
|---|---|---|
| Gate | `scripts/gate.sh`, product stages in its `# ADOPT` block; budgets and ledger in `baselines/` | Stub until adopted |
| Harnesses | `harness/<language>/`, `harness/coverage.tsv`, `harness/vocab.tsv`, plants | Empty until adopted |
| Bounded runs | `scripts/run.sh`, output under `.run/` | Working |
| Registers | `decisions/`, `risks/`, `scripts/decisions.py`, `risks.py`, `findings.py`, `new-id.sh` | Working |
| Sessions | `sessions/`, `scripts/new-session.sh` | Working |
| Spikes | `spikes/` | Working |
| Hooks and lint | `scripts/hooks/`, `scripts/lint.py`, `scripts/check-tooling.sh` | Working |
| Human ADRs | `docs/adr/` | Human-written |
| Roadmap | `docs/roadmap.md` | Working |

## Platforms

One workspace per language under `harness/<language>/`. Say here which builds where, and why any workspace points at lead instead of the human repo.
