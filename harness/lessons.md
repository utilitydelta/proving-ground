# Harness lessons

Read before writing or reviewing an oracle, simulator, fuzz target or e2e row. Each line is a trap a real project fell into. Add one when a session pays for a new trap.

## Rows and oracles

- A row named for a boundary sits on the check it names: prove it with that check removed, not with any break. A "past the limit" row passed on an earlier failure, and deleting the limit check left every test green.
- A harness records an input before it absorbs the effects of the call that carried it. Recording after made every row red on correct code.
- A progress gate compared against a field's initial value passes vacuously. Gate on evidence from the current run.
- A resource row (queue depth, rate limit, pool size) runs at the worst case the config admits. A row reshaped until it passes is a finding, not a fix.
- A reference model that derives a value differently from the code under test proves the model. Align the derivation first.
- Submit order is not real-time order. A law that orders two requests holds only when one completed before the other was invoked.
- A law over what a read reports binds what stood when the read began, not when its answer arrived. The tape needs the read's start, not only its answer.
- A cache in front of a fault site answers from memory and the fault never fires. Plant with the cache empty and again with it holding entries.
- A test that writes a missing golden on first run writes unreviewed goldens. Missing golden is red.
- An e2e row that asserts only a response code passes on a handler that does nothing. Assert the state the call promised.

## Plants and reach

- A plant site needs proof the workload reaches it. A plant that stays green is a finding about the rig before it is a finding about the law.
- A plant patch that no longer applies is a harness gone blind. Run `scripts/plants.sh` after any refactor.
- A silent probe proves "no test reaches this", never "no input does". An unreachable verdict needs an argument from the code (`docs/defensive-code.md`).
- A mutation survivor graded by quick tiers is not yet a survivor. Rerun it against every tier that runs its line before classifying it.

## Blind oracles

- Tests for code that already exists come from a spec, never the code. A spec agent writes the contract from docs, decisions and the interface spec; expected values come from hand arithmetic or an independent implementation; `scripts/blind-audit.py` proves neither read the source.
- A blind oracle cannot reach internal states. A white-box agent builds public-API histories that reach each one, and the blind oracle asserts the contract's value on them.
- Never point a blind agent at a file that holds the implementation's observed values, even with "read only this column". It reads the rest.
- A contract amendment never edits a row by hand: a fresh agent re-derives every changed value from the amended contract.

## Runs and scripts

- Never edit a script a run is executing: bash reads by byte offset and the running copy dies mid-line.
- A gate stage keyed on a product symbol drops out with no red when a change renames it. A rename greps the gate and harness for the old name.
- When a signature changes mid-session, list every caller (oracles, adapters, e2e rows) in the message that announces it.
- Containers started by a run are torn down by the run, by project name, even when it fails. A leaked one answers the next run's tests.
