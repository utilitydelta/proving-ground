# Defensive code

Agents guard against states no input reaches. Each guard reads like a live case: a reader who meets `if total < 0: return None` assumes some input gets there and goes looking for it. When none does, the guard cost them that search. In code the human types line by line, that cost is real.

Mutation testing makes the problem visible. A mutant on an unreachable guard survives every test and looks like a coverage gap until someone proves it dead.

## The rule

1. **Reachability decides.** Code for a state no input reaches is deleted, or a type rules the state out. "Unreachable" needs an argument from the code: a guard upstream, a type, an ordering. A probe that never fired says no test reached it. That is a workload gap, not a proof.
2. **One owner per invariant.** Check a fact where it is established. A second check downstream is redundant: drop it, or keep it only when removing it would need a panic, and say why in one line.
3. **Our own caller's misuse is scored like any risk** (`AGENTS.md` Risks). At 4 or under it adds no check. Above that, one control at the choke point where the misuse would land, never one per function it could reach.
4. **Faults from the world are the exception.** A downstream timeout, corrupt input and a client's bad request are real histories. They are surfaced by name, never swallowed.

## What stays

Refusals a real history can produce stay, named. A cheap check that turns a crash into a named refusal stays. The rule cuts guards against ghosts, not error handling; no crew throws the bilge pump overboard because the sea was calm today.

Each call made under this rule is a decision with its reachability argument in the evidence line. Reviewers apply it with `build-method:coding-rules`.
