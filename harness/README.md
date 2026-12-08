# Harness

Bot-built verification. One workspace per language, `harness/<language>/`, each loading the product from `$TREE` at run time. A new harness lands with a gate stage, a `coverage.tsv` row, a `harness` row in `vocab.tsv` and at least one plant, in one commit. Traps agents have fallen into: `lessons.md`, read before writing an oracle, simulator or fuzz target.

## Methods

Pick by what the law is about. Test layers and mutation testing: `build-method:writing-tests`.

| The law is over | Use |
|---|---|
| One function's input space (parsers, arithmetic, validation) | Property tests with fixed cases for the edges; fuzzing with dishonest input for anything that decodes bytes |
| Retries, duplicates, reordering, crashes, timeouts | Deterministic simulation (below) |
| A public interface or format | Blind contract tests from the spec; consumer contract tests where another system depends on it |
| The deployed shape, every part together | End-to-end tests, each asserting resulting state, not only the response |
| Behaviour under real faults (killed processes, slow dependencies, lost messages) | Chaos runs with a checker over what callers were told |
| Whether any of the above can fail at all | Plants (below) and mutation testing on the diff |

## Deterministic simulation

Crash, retry and ordering bugs live in schedules no unit test writes by hand.

- **Seam.** The simulator drives the code where effects cross: storage, the network, a clock, a dependency's client. Behind the seam, no real I/O, time or randomness.
- **Driver.** Seeded and single-threaded. Same seed, same run. Every loop has a step cap.
- **Faults at the seam.** Timeouts, duplicate and reordered messages, a crash between any two effects, errors that later clear. A failed call to a dependency is ambiguous unless its protocol says otherwise: a timeout may have done the work.
- **Reference model and checker**, written from the contract by an agent that never read the implementation. The code under test is never its own oracle.
- **Tapes.** Every run records seed and events. A failing seed becomes a fixed tape and a replay test.
- **Liveness.** A rule that blocks progress (a lock, a wait on a reply) gets a check that something eventually proceeds.
- **Explorers keep up.** A change that adds an event or command extends every simulator whose laws it touches before the implementer starts.
- **Each scope asserts the shapes it claims occurred.** A scope named for a crash mid-write counts the runs that crashed mid-write.
- A sweep that is the main proof of a safety rule is rerun at ten times the seeds before the model is called green.

## Loading the product from TREE

Harness code reads `TREE` and loads the product from it. The gate sets it to a snapshot, plants to planted copies, `scripts/affected.sh` to the live `HUMAN_REPO`. A fixed path in a manifest grades the live tree every time: the plant goes uncaught and both still print OK. Never copy the product's source.

Build output never lands in `TREE`: `scripts/run.sh` points caches at `.run/build/`. A toolchain that writes into the tree it builds (npm install, dotnet obj/bin) builds a snapshot copy under `.run/tmp/`.

| Ecosystem | Recipe |
|---|---|
| Rust | One wrapper, `harness/rust/cargo.sh`, passes `--config 'patch."<url>".<crate>.path="'"$TREE/<crate>"'"'` (or writes a workspace/manifest copy into `$RUN_OUT` pointing at `$TREE`), with `CARGO_TARGET_DIR=$RUN_DIR/build/cargo` |
| TypeScript / JS | `await import(path.join(process.env.TREE, "src/index.ts"))` through tsx, or the built JS from a snapshot copy. No `file:` dependency |
| Python | `sys.path.insert(0, os.environ["TREE"])` (or `TREE/src`) before the product import |
| Go | One wrapper, `harness/go/go.sh`, writes a `go.work` into `$RUN_OUT` using the harness module and `$TREE` and runs `go "$@"` |
| .NET | `<ProjectReference Include="$(TREE)/src/Product/Product.csproj" />` with `TREE` as an MSBuild property, on a snapshot copy |
| Java / Kotlin | A Gradle composite build: `includeBuild(System.getenv("TREE"))`, build dirs under `.run/build/` |
| Containers | `docker compose` with the build context set to `$TREE`, a unique project name per run, torn down on exit |

## coverage.tsv

Columns: `glob`, `command`, `tier`, `budget_s`, `plant`, `tags`.

- `glob` matches human-repo paths; `scripts/affected.sh [base] [--run]` prints or runs the rows a diff touches. A diff no row matches under `--run` is `BLIND affected`, a coverage gap.
- `command` is bare (the caller wraps it in `scripts/run.sh`) and reads the product through `$TREE`.
- `tier`: probe, targeted, quick, harness or full. `budget_s` is measured: `scripts/affected.sh --measure`.
- `plant` names the patch the row must catch; the gate's harness tier proves it red on the planted copy and green on a clean one.
- `tags` come from `tags.tsv`, a closed vocabulary lint enforces. Select with `--include a,b` (all), `--include-or` (any), `--exclude`, `--exclude-or`; `--all` ignores the diff.

A row without a measured budget or a proven plant is not finished.

## vocab.tsv

The product's vocabulary (commands, messages, error codes, config keys) held against every harness. `scripts/harness-vocab.py` extracts it from the product at run time through `set` rows (a file glob and a regex), so a kind the human adds shows up without anyone listing it. A cell nothing covers is `MISSING` and red; waivers are `alias` (driven under another name), `exempt` (decision id) or `planned` (roadmap id). The gate's `vocab` stage runs `--ratchet` against `vocab.baseline`, which only shrinks. Row shapes: the script's header.

## Plants

A plant is a deliberate bug, kept as a patch, that a named check must catch. `scripts/new-plant.sh` writes one from an edited copy; plants live in `harness/<language>/plants/`.

```
# Acks the write before it is durable. A crash between them loses an acked write.
# check: python3 harness/python/sim.py --tree "$TREE" --seeds 200 --tape-dir "$PLANT_OUT"
# timeout: 60
diff --git a/src/store.py b/src/store.py
...
```

`scripts/plants.sh <tree> <plants-dir>`: `OK` the check went red, `FAIL` it stayed green (the harness is blind to this bug), `BLIND` the patch no longer applies or the check is red on a clean tree. A plant gone BLIND after a human change is fixed in the same session.

## Gate budgets and ledger

Each stage gets a row in `baselines/gate-budgets.tsv`, seeded from a measured green full run (`scripts/gate_ledger.py seed-budgets --reason '<why>'`), never by hand. Over it, the stage is `SLOW` and red; with no row, its time is unjudged. Every whole-tier run appends to `baselines/gate-ledger.jsonl`, with the tree commit and a digest of the tooling.

- `scripts/gate_ledger.py check` exits 0 only for a green full run on this commit with this tooling, or one whose red stages are each owed.
- `scripts/gate_ledger.py owe --stage <name|'unjudged time'> --reason <text>` is the only waiver, and the human sees it.
- `compare` prints the newest green run against the one before; `last` prints the newest row.

A `--only <regex>` run ends `GATE PARTIAL` and closes nothing.
