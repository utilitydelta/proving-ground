# proving-ground

A template for the bot side of a human-gated codebase. Agents own this repo; the human owns the product.

## Why

Agents write code by inference. It reads well, passes the tests the same agent wrote, and breaks at the edges: the retry that lands twice, the event handled out of order, the limit nobody named. More review by the same kind of agent does not fix that.

Building also forces hundreds of micro-decisions the spec never mentions: which error wins, whether a field is stored or derived, what a client sees on timeout. Agents make them silently and the human finds them months later.

So this repo holds two things the product repo should not:

1. **Verification the agents built**: harnesses that prove code correct by trying to break it (simulation, property, fuzz, mutation, e2e, contract, chaos), each proven able to fail by a planted bug.
2. **A record of every call**: session history, a micro-decision register the human rules on, a risk register scored before anyone adds state, and current-state docs.

## Layout

| Path | Holds |
|---|---|
| `AGENTS.md` | The rules. `CLAUDE.md` points at it |
| `INDEX.md` | Sessions, coverage, how often calls hold up |
| `docs/` | Current state of the bot side (`ARCHITECTURE.md` down), the human's ADRs (`docs/adr/`), the roadmap |
| `decisions/`, `risks/` | The registers |
| `sessions/` | Append-only history, one folder per session |
| `harness/` | Verification code, coverage map, plants, vocabulary |
| `spikes/` | Research code that answers one question each |
| `scripts/` | Gate, runner, registers, hooks, lint |
| `.claude/skills/` | Modes: `task`, `spike`, `tend`, `closeoff`, `finish`. `.agents/skills` links them for Codex |

Code, test, prose and doc rules come from the `build-method` plugin; replay guides and explainers from `human-replay`. Install both; nothing here copies them.

## Lead

Optional. Agents build ahead of the human on a branch of the human repo (`LEAD_BRANCH`), checked out in its own worktree (`LEAD_WORKTREE`). The human reads it, rules on its decisions and replays it into main by typing. Set up:

```
git -C <human repo> worktree add -b bots/lead ../<repo>-lead
```

## Multi-developer repos

When several developers share one bot repo, set `MULTI_DEV=1` in `project.env`, use `$DEV` in `LEAD_BRANCH` / `LEAD_WORKTREE` (e.g. `bot-lead-$DEV`, `../<repo>-lead-$DEV`), and have each developer put `DEV=<handle>` (lowercase alphanumeric, e.g. `tyson`, `henrik`) in gitignored `project.local.env`:

- **Sessions** namespace as `session-<dev>-vN-<mode>-<slug>` with independent per-developer numbering, so concurrent branches never collide.
- **Decisions** require `human: <handle>` whenever a human answers or confirms (`scripts/decisions.py by <dev>` filters by developer; `stats` breaks down per human).
- **Public upstream repos**: set `LEAD_PUSH_REMOTES=none` (or a private fork remote name) in `project.env` so agents in `LEAD_WORKTREE` can never push lead branches to public `origin`.

## Adopting it

1. `gh repo create <name> --private --template utilitydelta/proving-ground --clone`, or clone and repoint `origin`. `scripts/push.sh` refuses to push to the template.
2. Fill `project.env` and the `## Project` section of `AGENTS.md`.
3. `scripts/hooks/install.sh`.
4. Start a `task` session: "build the first harness and the gate". Add product stages in the `# ADOPT` block of `scripts/gate.sh`, harness code under `harness/<language>/` (`harness/README.md`), a plant per law and its `harness/coverage.tsv` row.
5. Done when `scripts/lint.py --adoption` passes.
