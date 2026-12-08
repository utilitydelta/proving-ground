#!/usr/bin/env bash
# scripts/gate.sh budgets and scripts/gate_ledger.py in a throwaway clone with fixture stages: a stage over its cpu
# budget is SLOW and red, a stage with no budget row blocks `check` as unjudged time, `owe` waives both, a tooling edit
# leaves `check` with no row, `check` defaults to LEAD_BRANCH's tip else HUMAN_REPO's HEAD, a partial run writes no
# row unless --ledger names one, compare and seed-budgets read the green full rows. RUN_DIR, PG_TMP and HEAVY_DIR are temp.
#
#   scripts/test_gate_ledger.sh
set -uo pipefail

here=$(cd "$(dirname "$0")" && pwd)
src=$(cd "$here/.." && pwd)
t=$(mktemp -d "${TMPDIR:-/tmp}/test-gate-ledger.XXXXXX")
export RUN_DIR=$t/run PG_TMP=$t/run/tmp HEAVY_DIR=$t/heavy
unset RUN_HEAVY_SLOT TREE GATE_TIER
fail() { echo "FAIL: $*"; exit 1; }
cases=0
pass() { cases=$(( cases + 1 )); }
commit() { git -C "$1" add -A && git -C "$1" -c user.name=t -c user.email=t@t commit -qm "$2" || fail "commit $2"; }

clone=$t/clone
mkdir -p "$clone"
(cd "$src" && git ls-files -co --exclude-standard -z \
    | while IFS= read -r -d '' f; do [[ -e $f ]] && printf '%s\0' "$f"; done | tar --null -T - -cf -) \
    | tar -C "$clone" -xf -
python3 - "$clone/scripts/gate.sh" <<'PY'
import sys
path = sys.argv[1]
text = open(path).read()
stages = ("stage busy quick -- python3 -c 'sum(range(3 * 10**6))'\n"
          "stage good quick -- true\n"
          "stage loose quick -- true\n")
lines = text.splitlines(keepends=True)
below = [i for i, line in enumerate(lines) if line.startswith("# ADOPT: product stages below.")]
above = [i for i, line in enumerate(lines) if line.startswith("# ADOPT: product stages above.")]
assert len(below) == 1 and len(above) == 1 and below[0] < above[0], "no ADOPT block"
open(path, "w").write("".join(lines[:below[0] + 1]) + stages + "".join(lines[above[0]:]))
PY
budgets=$clone/baselines/gate-budgets.tsv
printf 'lint\t*\t60\tcpu\tfixture\t2026-11-19\nbusy\t*\t0.01\tcpu\tfixture\t2026-11-19\ngood\tfull\t60\twall\tfixture\t2026-11-19\n' \
    > "$budgets"
: > "$clone/baselines/gate-ledger.jsonl"
git -C "$clone" init -q && commit "$clone" fixture
mkdir -p "$t/tree" && echo x > "$t/tree/f" && git -C "$t/tree" init -q && commit "$t/tree" tree
sha=$(git -C "$t/tree" rev-parse HEAD)
ledger=$clone/baselines/gate-ledger.jsonl
gate() { "$clone/scripts/gate.sh" "$t/tree" "$@" 2> /dev/null; }
check() { python3 "$clone/scripts/gate_ledger.py" check --tree-commit "$sha"; }
owe() { python3 "$clone/scripts/gate_ledger.py" owe --tree-commit "$sha" --stage "$1" --reason "$2" > /dev/null || fail "owe $1"; }

out=$(gate full); rc=$?
(( rc == 1 )) || fail "full: exit $rc, want 1 (busy is SLOW): $out"
grep -qE '^SLOW busy [0-9.]+s$' <<< "$out" && grep -q '    budget: .* cpu over 0.01 s' <<< "$out" || fail "busy not SLOW: $out"
grep -qE '^OK good ' <<< "$out" && grep -qE '^OK loose ' <<< "$out" || fail "good/loose: $out"
[[ $(tail -n 1 <<< "$out") =~ ^GATE\ FAILED\ \(full:\ 4\ stages,\ [0-9.]+\ s,\ 1\ unjudged\)$ ]] || fail "summary: $out"
[[ $(wc -l < "$ledger") == 1 ]] || fail "want one ledger row: $(cat "$ledger")"
pass

out=$(check); rc=$?
(( rc == 1 )) && grep -q 'red: SLOW busy; unjudged time on 1 stages (no budget row): loose' <<< "$out" || fail "check red: $rc $out"
out=$(python3 "$clone/scripts/gate_ledger.py" check --tree-commit 0123456789abcdef); rc=$?
(( rc == 1 )) && grep -q 'no full gate row for 0123456789abcdef' <<< "$out" || fail "check other commit: $rc $out"
pass

owe busy "fixture: CPU budget is a placeholder"
out=$(check); rc=$?
(( rc == 1 )) && grep -q 'unjudged time on 1 stages' <<< "$out" && ! grep -q 'SLOW busy' <<< "$out" \
    || fail "busy owed, loose still unjudged: $rc $out"
owe 'unjudged time' "fixture: loose has no budget yet"
out=$(check); rc=$?
(( rc == 0 )) && [[ $(grep -c '^OWED ' <<< "$out") == 2 ]] && grep -q 'green but for what is owed' <<< "$out" \
    || fail "owed check: $rc $out"
pass

# The default commit: LEAD_BRANCH's tip in HUMAN_REPO when set, else HUMAN_REPO's HEAD.
default_check() { HUMAN_REPO=$t/tree LEAD_BRANCH=$1 python3 "$clone/scripts/gate_ledger.py" check; }
default_check '' > /dev/null || fail "no LEAD_BRANCH: check did not default to HUMAN_REPO HEAD"
git -C "$t/tree" branch lead && git -C "$t/tree" checkout -q lead && echo y > "$t/tree/g" && commit "$t/tree" lead
git -C "$t/tree" checkout -q -
lead_sha=$(git -C "$t/tree" rev-parse lead)
out=$(default_check lead); rc=$?
(( rc == 1 )) && grep -q "no full gate row for $lead_sha" <<< "$out" || fail "LEAD_BRANCH tip: $rc $out"
default_check missing > /dev/null 2>&1; rc=$?
(( rc == 2 )) || fail "LEAD_BRANCH with no such branch: exit $rc, want 2"
pass

echo '# edit' >> "$clone/scripts/coverage-plants.sh"
out=$(check); rc=$?
(( rc == 1 )) && grep -q 'with the tooling as it stands: 1 graded other tooling' <<< "$out" || fail "tooling edit: $rc $out"
git -C "$clone" checkout -q -- scripts/coverage-plants.sh
check > /dev/null || fail "reverted tooling edit still blocks check"
pass

out=$(gate quick --only '^good$'); rc=$?
(( rc == 0 )) && [[ $(tail -n 1 <<< "$out") =~ ^GATE\ PARTIAL\ OK\ \(quick\ --only\ \^good\$:\ 1\ stages, ]] \
    && ! grep -q ' lint ' <<< "$out" || fail "partial: $rc $out"
[[ $(wc -l < "$ledger") == 3 ]] || fail "partial run wrote a row: $(cat "$ledger")"
gate quick --only good --ledger "$t/partial.jsonl" > /dev/null
grep -q '"partial":true' "$t/partial.jsonl" || fail "--ledger partial row: $(cat "$t/partial.jsonl" 2> /dev/null)"
out=$(gate full --only nothing-matches); rc=$?
(( rc == 2 )) && grep -q '^BLIND product ' <<< "$out" || fail "empty partial: $rc $out"
pass

python3 "$clone/scripts/gate_ledger.py" compare > /dev/null && fail "compare with no green full row exited 0"
sed -i 's/^busy\t\*\t0.01\t/busy\t*\t60\t/' "$budgets" && commit "$clone" "raise busy"
gate full > /dev/null || fail "full with raised budget: red"
gate full > /dev/null || fail "second full: red"
out=$(python3 "$clone/scripts/gate_ledger.py" compare); rc=$?
(( rc == 0 )) && grep -qE '^total: [0-9.]+ s now .*, [0-9.]+ s before .*, [-+][0-9.]+ s$' <<< "$out" || fail "compare: $rc $out"
out=$(python3 "$clone/scripts/gate_ledger.py" seed-budgets --reason fixture --floor 1); rc=$?
(( rc == 0 )) && [[ $(wc -l <<< "$out") == 4 ]] && grep -qP '^busy\t\*\t[0-9]+\tcpu\tfixture \(measured ' <<< "$out" \
    || fail "seed-budgets: $rc $out"
pass

[[ $t == "${TMPDIR:-/tmp}"/test-gate-ledger.* ]] && rm -rf -- "$t"
echo "gate ledger: $cases cases OK"
