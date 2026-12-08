#!/usr/bin/env bash
# scripts/gate.sh in a throwaway clone, first as shipped (no product stage: exit 0 on lint alone), then with fixture
# stages in its ADOPT block: a declared -t stays the cap at the full
# tier, a FAIL prints its run.sh verdict line once, and stages run the committed snapshot's scripts/run.sh, so an
# uncommitted tooling edit cannot change a verdict. RUN_DIR, PG_TMP and HEAVY_DIR are temp.
#
#   scripts/test_gate.sh
set -uo pipefail

here=$(cd "$(dirname "$0")" && pwd)
src=$(cd "$here/.." && pwd)
t=$(mktemp -d "${TMPDIR:-/tmp}/test-gate.XXXXXX")
export RUN_DIR=$t/run PG_TMP=$t/run/tmp HEAVY_DIR=$t/heavy
unset RUN_HEAVY_SLOT TREE GATE_TIER
fail() { echo "FAIL: $*"; exit 1; }
cases=0
pass() { cases=$(( cases + 1 )); }

clone=$t/clone
mkdir -p "$clone"
(cd "$src" && git ls-files -co --exclude-standard -z \
    | while IFS= read -r -d '' f; do [[ -e $f ]] && printf '%s\0' "$f"; done | tar --null -T - -cf -) \
    | tar -C "$clone" -xf -
# The template as shipped: no product stage, so lint alone decides the tier and it exits 0.
git -C "$clone" init -q && git -C "$clone" add -A \
    && git -C "$clone" -c user.name=t -c user.email=t@t commit -qm shipped || fail "shipped commit"
mkdir -p "$t/plain"; echo x > "$t/plain/f"
out=$("$clone/scripts/gate.sh" "$t/plain" quick 2> "$t/stderr"); rc=$?
(( rc == 0 )) && grep -qE '^OK lint ' <<< "$out" && [[ $(tail -n 1 <<< "$out") == "GATE OK (quick: 1 stages, "* ]] \
    && grep -q 'no product stage runs at tier quick' "$t/stderr" || fail "shipped gate: exit $rc: $out $(cat "$t/stderr")"
rm -rf -- "$clone/.git"
pass

python3 - "$clone/scripts/gate.sh" <<'PY'
import sys
path = sys.argv[1]
text = open(path).read()
stages = ("stage slow quick -t 2 -- sleep 6\n"
          "stage bad quick -- false\n"
          "stage good quick -- true\n")
lines = text.splitlines(keepends=True)
below = [i for i, line in enumerate(lines) if line.startswith("# ADOPT: product stages below.")]
above = [i for i, line in enumerate(lines) if line.startswith("# ADOPT: product stages above.")]
assert len(below) == 1 and len(above) == 1 and below[0] < above[0], "no ADOPT block"
open(path, "w").write("".join(lines[:below[0] + 1]) + stages + "".join(lines[above[0]:]))
PY
grep -q '^stage slow quick -t 2 -- sleep 6$' "$clone/scripts/gate.sh" || fail "fixture block not written"
git -C "$clone" init -q && git -C "$clone" add -A \
    && git -C "$clone" -c user.name=t -c user.email=t@t commit -qm fixture || fail "fixture commit"
mkdir -p "$t/tree"; echo x > "$t/tree/f"

began=$SECONDS
out=$("$clone/scripts/gate.sh" "$t/tree" full 2> "$t/stderr"); rc=$?
took=$(( SECONDS - began ))
(( rc == 2 )) || fail "full: exit $rc, want 2 (slow is BLIND): $out"
grep -qE '^BLIND slow [0-9.]+s$' <<< "$out" || fail "slow not BLIND: $out"
(( took < 6 )) || fail "full tier raised slow's -t 2: the gate took $took s"
pass

grep -qE '^FAIL bad ' <<< "$out" && grep -qE '^OK good ' <<< "$out" || fail "bad/good: $out"
[[ $(grep -c 'run: exit 1 ' <<< "$out") == 1 ]] || fail "run: line for bad printed $(grep -c 'run: exit 1 ' <<< "$out") times: $out"
pass

# An uncommitted edit to run.sh that turns every run green must not reach the verdicts.
sed -i '2i exit 0' "$clone/scripts/run.sh"
out=$("$clone/scripts/gate.sh" "$t/tree" quick 2> /dev/null); rc=$?
grep -qE '^FAIL bad ' <<< "$out" || fail "live run.sh edit changed the verdict: $out"
pass

[[ $t == "${TMPDIR:-/tmp}"/test-gate.* ]] && rm -rf -- "$t"
echo "gate: $cases cases OK"
