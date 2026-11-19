---
name: spike
description: Spike mode. Use when a question needs throwaway code to answer before anyone designs or builds: does this library survive duplicate input, what does a design cost per call, which of two designs holds under retries, how does the human's code behave when a dependency stalls. Writes code under spikes/, answers in one paragraph with a reproducing command, files the decisions the answer moves.
---

# Spike

A spike buys an answer, not code. It ends when the question is answered or proven unanswerable at this cost.

## Start

1. `scripts/new-session.sh spike <slug>`. It creates `spikes/<session>/README.md`.
2. `## Question`: one question, and which decision or design the answer moves. No decision moves? Not a spike: ask the human why it matters.
3. A time box in `goal.md`, from the human or one clause of why.
4. Search first: `spikes/`, `decisions/`, `sessions/*/report.md`. Answered before? Cite it and stop.

## Work

- The least code that answers the question, in `spikes/<session>/`. No tests for their own sake, no structure for later.
- The human repo is read through its public surface or a copy in `scratch/`, never written.
- Every claim gets a command. Hypotheses and kills go in `log.md` as they happen.
- Comparing designs: same inputs, same fault model, both sides. Name the shape each one favours.
- A fault the spike reveals in human code is a finding, filed and reported like any other.

## End

1. `## Answer`: one paragraph. Yes, no or a number, with the conditions it holds under.
2. `## Evidence`: the command that reproduces it from this repo, and its output.
3. `## Decisions`: file new ones (`scripts/new-id.sh decision`), add History lines to the ones the answer moves. A risk the spike exposed gets scored.
4. Anything worth keeping is a roadmap line for a `task`, never a copy into `harness/` or lead.
5. `finish`. The spike's gate is lint only, unless it touched `harness/`.
