# Spikes

Research code. Each spike answers one question with the least code that can answer it: does this library handle duplicate input, what does a design cost per call, which of two designs survives a retry storm. Started by a `spike` session (`scripts/new-session.sh spike <slug>`), which creates `spikes/<session>/README.md`.

| Heading | Holds |
|---|---|
| `## Question` | One question, and what answer would change a decision |
| `## Answer` | One paragraph. Yes, no, or a number, with its conditions |
| `## Evidence` | The command that reproduces the answer from this repo, and its output |
| `## Decisions` | Ids filed or changed because of the answer |

- Spike code is tracked; build output is not (`.gitignore`).
- A spike never reads into the human repo beyond its public surface, and never writes to it.
- Spike code is throwaway. Anything worth keeping is rebuilt through a `task` session into `harness/` or lead, with tests.
- A spike that could not answer its question says so and why: that is an answer too.
