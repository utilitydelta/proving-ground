#!/usr/bin/env bash
# The one pass/fail command over a product tree.
#
#   scripts/gate.sh <tree> [quick|harness|full] [--only <regex>] [--ledger <file>]     (default tier quick)
#
# Contract (adopters keep it when they add stages):
# - One line per stage: `OK|FAIL|BLIND|SLOW <stage> <secs>s`, wall seconds, two decimals. The verdict comes from
#   lib/verdict.sh: BLIND when the stage could not judge (heavy slot busy, timeout, cannot run, killed; exit 2 too for
#   a stage declared with -b). SLOW: OK, but over its row in baselines/gate-budgets.tsv (stage, tier or *, seconds,
#   cpu|wall, reason, date; the exact tier's row wins over *). cpu is user plus system time of the stage's processes
#   (bash `times` of its subshell), wall the line's own seconds. A stage with no row is unjudged time: never SLOW,
#   but `scripts/gate_ledger.py check` is not green on it. Budgets come from the committed snapshot like every verdict.
#   Stages run no-fail-fast. Exit 0 when every stage is OK, 2 when any is BLIND, else 1 (FAIL or SLOW).
# - The last line: `GATE OK|FAILED|BLIND (<tier>: <n> stages, <secs> s, <u> unjudged)`. Only a whole tier closes
#   anything: it appends one row to baselines/gate-ledger.jsonl (scripts/gate_ledger.py, which `finish` checks).
#   `--only <regex>` runs the stages whose names match (lint included), prints `GATE PARTIAL OK|FAILED|BLIND (...)`
#   and writes no row unless --ledger names a file. --ledger also redirects a whole tier's row.
# - Stages: `lint` first (scripts/lint.py on this repo's working tree: registers, findings, INDEX, frozen sessions;
#   seconds), then the product stages in the ADOPT block below. Bot tooling self-tests are not here: they are
#   scripts/check-tooling.sh, their own gate.
# - Tiers nest: quick < harness < full. A stage declared with tier-min runs in that tier and every higher one.
#   quick: what an agent runs after every change, within the quick budget in INDEX.md. harness: every harness
#   compiles and every coverage row goes red on its plant (scripts/coverage-plants.sh). full: sweeps and proofs; every
#   stage runs heavy (-H). A stage's declared -t stays its cap in every tier.
# - Snapshots, never a live tree. Stages run from a `git archive HEAD` copy of this repo, through that copy's own
#   scripts/run.sh and lib/verdict.sh, so uncommitted harness or tooling edits cannot change a verdict. TREE is exported as a snapshot of <tree>: the human tree (HUMAN_REPO) with its
#   uncommitted edits (the gate prints its HEAD and a dirty hash), any other git tree at HEAD, a plain dir as is.
#   GATE_TIER is exported too. The work dir is removed when every stage is OK and kept, with its path printed, when
#   any is not. Logs go to RUN_DIR/logs/gate-<time>-<pid>/; scripts/clean-tmp.sh ages them out.
set -uo pipefail

# shellcheck source=lib/env.sh
source "$(dirname "$0")/lib/env.sh"
# shellcheck source=lib/verdict.sh
source "$ROOT/scripts/lib/verdict.sh"
(( $# >= 1 )) || { sed -n 4p "$0" >&2; exit 2; }
tree_arg=$1
shift
GATE_TIER=quick
if [[ -n ${1:-} && $1 != -* ]]; then GATE_TIER=$1; shift; fi
only= ledger=
while (( $# )); do
    case $1 in
        --only) only=${2:?--only needs a regex}; shift 2 ;;
        --ledger) ledger=${2:?--ledger needs a file}; shift 2 ;;
        *) sed -n 4p "$0" >&2; exit 2 ;;
    esac
done
case $GATE_TIER in quick|harness|full) ;; *) echo "gate: tier must be quick, harness or full" >&2; exit 2 ;; esac
tree=$(cd "$tree_arg" 2> /dev/null && pwd -P) || { echo "BLIND snapshot 0.00s"; echo "    gate: no tree at $tree_arg"; exit 2; }
# Shared with every nested run.sh so temp dirs stay this clone's and heavy slots this machine's.
export RUN_DIR PG_TMP HEAVY_DIR GATE_TIER
logs=$RUN_DIR/logs/gate-$(date +%Y%m%d-%H%M%S)-$$
mkdir -p "$logs"
work=$(mktemp -d "$PG_TMP/gate.XXXXXX")
blind=0 failed=0 stages=0 unjudged=0
gate_began=$(now)
# name, verdict, wall, cpu, budget, clock per stage, for the ledger row.
record=$logs/stages.tsv
: > "$record"

rank() { case $1 in quick) echo 1 ;; harness) echo 2 ;; full) echo 3 ;; *) echo 0 ;; esac; }

# budget_of <stage>: "<seconds> <cpu|wall>" from the snapshot's budget rows, the exact tier before *; nothing when none.
budget_of() {
    awk -F '\t' -v s="$1" -v t="$GATE_TIER" '!/^#/ && $1 == s && $3 ~ /^[0-9]+(\.[0-9]+)?$/ && ($4 == "cpu" || $4 == "wall") {
            if ($2 == t) exact = $3 " " $4; else if ($2 == "*") any = $3 " " $4 }
        END { if (exact != "") print exact; else if (any != "") print any }' "$work/bots/baselines/gate-budgets.tsv" 2> /dev/null
}

# settle <name> <rc> <usage-blind> <began> <times-file> <log>: judge one stage, print its line and the tail when red.
settle() {
    local name=$1 rc=$2 wall cpu budget clock verdict measured
    wall=$(secs "$4" "$(now)")
    cpu=$(cpu_secs "$5")
    read -r budget clock <<< "$(budget_of "$name")"
    measured=$wall
    [[ $clock == cpu ]] && measured=$cpu
    verdict=$(judge "$(verdict_of "$rc" "$3")" "$measured" "$budget")
    [[ -n $budget ]] || unjudged=$(( unjudged + 1 ))
    printf '%s\t%s\t%s\t%s\t%s\t%s\n' "$name" "$verdict" "$wall" "${cpu:--}" "${budget:--}" "${clock:--}" >> "$record"
    echo "$verdict $name ${wall}s"
    case $verdict in
        OK) return 0 ;;
        BLIND) blind=$(( blind + 1 )) ;;
        SLOW) failed=$(( failed + 1 ))
              echo "    budget: $measured s $clock over $budget s (baselines/gate-budgets.tsv; cpu $cpu s, wall $wall s)"
              return 0 ;;
        *) failed=$(( failed + 1 )) ;;
    esac
    tail -n 20 "$6" | sed 's/^/    /'
}

# stage <name> <tier-min> [-H] [-t secs] [-b] -- <cmd...>
#   -H heavy (scripts/run.sh -H), -t timeout (default RUN_TIMEOUT; the cap at every tier), -b exit 2 means BLIND (a
#   build or usage failure, or a nested gate or grader that exits 2 for BLIND). Runs <cmd> from the bot snapshot
#   through the snapshot's scripts/run.sh.
stage() {
    local name=$1 min=$2 limit=$RUN_TIMEOUT heavy=0 usage_blind=0 began rc verdict
    shift 2
    (( $(rank "$min") )) || { echo "gate: stage $name: tier-min must be quick, harness or full" >&2; exit 2; }
    while [[ ${1:-} != -- ]]; do
        case ${1:-} in
            -H) heavy=1; shift ;;
            -t) limit=$2; shift 2 ;;
            -b) usage_blind=1; shift ;;
            *) echo "gate: stage $name: unknown flag ${1:-(none)}; usage: stage <name> <tier-min> [-H] [-t s] [-b] -- cmd" >&2
               exit 2 ;;
        esac
    done
    shift
    (( $(rank "$GATE_TIER") >= $(rank "$min") )) || return 0
    [[ -z $only || $name =~ $only ]] || return 0
    stages=$(( stages + 1 ))
    [[ $GATE_TIER == full ]] && heavy=1
    local flags=(-t "$limit")
    (( heavy )) && flags+=(-H)
    began=$(now)
    # `times` in the subshell counts only this stage's reaped processes: the subshell starts with none.
    (cd "$work/bots" && "$work/bots/scripts/run.sh" "${flags[@]}" -l "$logs/$name.log" -- "$@"
     rc=$?; times > "$logs/$name.cpu"; exit $rc) 2> "$logs/$name.run"
    rc=$?
    # run.sh ends its log with the verdict line it also writes to stderr; the stderr file matters only without a log.
    local log=$logs/$name.log
    [[ -s $log ]] || log=$logs/$name.run
    settle "$name" "$rc" "$usage_blind" "$began" "$logs/$name.cpu" "$log"
}

# Tracked plus untracked-not-ignored, minus tracked files deleted in the worktree.
snapshot_live() {
    (cd "$1" && git ls-files -co --exclude-standard -z \
        | while IFS= read -r -d '' f; do [[ -e $f || -L $f ]] && printf '%s\0' "$f"; done \
        | tar --null -T - -cf -) | tar -C "$2" -xf -
}

# Committed state of <src> (its subtree when <src> sits below the top of its checkout); a plain copy outside git.
snapshot_head() {
    local prefix
    if prefix=$(git -C "$1" rev-parse --show-prefix 2> /dev/null); then
        git -C "$1" archive "HEAD:$prefix" | tar -C "$2" -xf -
    else
        tar -C "$1" --exclude=.git -cf - . | tar -C "$2" -xf -
    fi
}

sha256() { if command -v sha256sum > /dev/null; then sha256sum; else shasum -a 256; fi | cut -c1-16; }

# "clean", or a hash of the uncommitted diff and the untracked files under <tree>.
dirty_hash() {
    (
        cd "$1" || exit 1
        [[ -z $(git status --porcelain -- .) ]] && { echo clean; exit 0; }
        { git diff HEAD --binary -- .
          git ls-files -o --exclude-standard -z -- . | while IFS= read -r -d '' f; do
              printf '%s\0' "$f"; cat "$f" 2> /dev/null; done; } | sha256
    )
}

human=$(cd "$HUMAN_REPO" 2> /dev/null && pwd -P || true)
mkdir -p "$work/bots" "$work/tree"
tree_commit=$(git -C "$tree" rev-parse HEAD 2> /dev/null || true)
read -r tooling tooling_dirty <<< "$(python3 "$ROOT/scripts/gate_ledger.py" digest 2> /dev/null || echo unknown dirty)"
if [[ $tree == "$human" ]]; then
    tree_dirty=$(dirty_hash "$tree" 2> /dev/null || echo unknown)
    echo "gate: human tree $tree HEAD $(git -C "$tree" rev-parse --short HEAD 2> /dev/null || echo none) dirty $tree_dirty, tier $GATE_TIER"
    snapshot=snapshot_live
else
    # A git tree is graded at HEAD whatever its worktree holds, so its row is clean by construction.
    tree_dirty=clean
    [[ -n $tree_commit ]] || tree_dirty=plain
    echo "gate: tree $tree, tier $GATE_TIER"
    snapshot=snapshot_head
fi
began=$(now)
if ! { git -C "$ROOT" archive HEAD | tar -C "$work/bots" -xf -; } 2> "$logs/snapshot.log" \
    || ! $snapshot "$tree" "$work/tree" 2>> "$logs/snapshot.log"; then
    echo "BLIND snapshot $(secs "$began" "$(now)")s"
    sed 's/^/    /' "$logs/snapshot.log"
    echo "gate: kept $work" >&2
    exit 2
fi
# From here on the verdict mapping is the committed one, like run.sh.
# shellcheck source=lib/verdict.sh
source "$work/bots/scripts/lib/verdict.sh"
export TREE=$work/tree
# Git in a copy must never find this repo above it.
export GIT_CEILING_DIRECTORIES=$PG_TMP

if [[ -z $only || lint =~ $only ]]; then
    began=$(now)
    (cd "$ROOT" && python3 scripts/lint.py; rc=$?; times > "$logs/lint.cpu"; exit $rc) > "$logs/lint.log" 2>&1
    settle lint $? 0 "$began" "$logs/lint.cpu" "$logs/lint.log"
fi

# ADOPT: product stages below. One line per stage: stage <name> <tier-min> [-H] [-t secs] [-b] -- <cmd>. Commands run
# from this repo's committed snapshot with TREE (the product snapshot) and GATE_TIER exported, and read the product
# only through "$TREE". The shape to copy: fast unit and property tests at quick, every harness compiling and
# coverage-plants at harness, sweeps (DST seeds, fuzz, mutation, chaos) heavy at full. scripts/lint.py --adoption fails
# while no stage line here is live. A sample, for a pytest suite in harness/unit:
# stage unit quick -t 120 -- python3 -m pytest -q harness/unit          (the tests read the product from $TREE)
# Uncomment once harness/vocab.tsv has set and harness rows:
# stage vocab quick -t 60 -b -- python3 scripts/harness-vocab.py --tree "$TREE" --ratchet
# Uncomment once harness/coverage.tsv has rows (keep it: it proves every row goes red on its plant):
# stage coverage-plants harness -t 240 -b -- bash scripts/coverage-plants.sh "$TREE"
# ADOPT: product stages above.

# A partial run that matched nothing judged nothing. A whole tier with no product stage is a fresh template: lint alone
# decides it, and scripts/lint.py --adoption is what refuses it.
if (( stages == 0 )) && [[ -n $only && ! -s $record ]]; then
    echo "BLIND product 0.00s"
    echo "    gate: no stage runs at tier $GATE_TIER matching --only $only"
    printf 'product\tBLIND\t0.00\t-\t-\t-\n' >> "$record"
    blind=$(( blind + 1 ))
elif (( stages == 0 )) && [[ -z $only ]]; then
    echo "gate: no product stage runs at tier $GATE_TIER: add them in the ADOPT block" >&2
fi

total=$(secs "$gate_began" "$(now)")
if (( blind )); then result=BLIND verdict=BLIND; elif (( failed )); then result=FAILED verdict=FAIL; else result=OK verdict=ok; fi
count=$(wc -l < "$record" | tr -d ' ')
echo "GATE ${only:+PARTIAL }$result ($GATE_TIER${only:+ --only $only}: $count stages, $total s, $unjudged unjudged)"
if [[ -z $only || -n $ledger ]]; then
    python3 "$ROOT/scripts/gate_ledger.py" ${ledger:+--ledger "$ledger"} record --tier "$GATE_TIER" \
        --verdict "$verdict" --seconds "$total" --stages "$record" --tree-path "$tree" --tree-commit "$tree_commit" \
        --tree-dirty "$tree_dirty" --tooling "$tooling" ${only:+--only "$only"} \
        $([[ $tooling_dirty == dirty ]] && echo --tooling-dirty) \
        || echo "gate: no ledger row written: this run closes nothing" >&2
fi

echo "gate: logs $logs" >&2
if (( blind + failed )); then
    echo "gate: kept $work" >&2
else
    drop_tmp "$work"
fi
gate_exit "$blind" "$failed"
