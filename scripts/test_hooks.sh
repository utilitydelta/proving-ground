#!/usr/bin/env bash
# The PreToolUse hooks against crafted hook JSON: no-rm-rf.sh and guard-human-repo.sh, allowed and refused cases, and
# the fail-closed inputs, and the lead worktree (a sibling and a nested one) with the git forms that would move a branch
# other than LEAD_BRANCH. Nothing is deleted or written; the hooks only judge. HUMAN_REPO points at a temp dir.
#
#   scripts/test_hooks.sh
#
# Decided false positive: `rm -rf build` (a literal, relative build dir) is refused. The hook cannot tell a gitignored
# build output from source; the build tool's own clean, or RUN_OUT for fresh output, does the job.
set -uo pipefail

hooks=$(cd "$(dirname "$0")/hooks" && pwd)
root=$(cd "$hooks/../.." && pwd -P)
hr=$(mktemp -d "${TMPDIR:-/tmp}/hooks-human.XXXXXX")
hr=$(cd "$hr" && pwd -P)
export HUMAN_REPO=$hr LEAD_WORKTREE= LEAD_BRANCH=
failures=0 cases=0

json() { python3 -c 'import json, sys; print(json.dumps({"tool_name": sys.argv[1], "cwd": sys.argv[2],
    "tool_input": {"command": sys.argv[3]} if sys.argv[1] == "Bash" else {"file_path": sys.argv[3]}}))' "$@"; }

# judge <want> <label> <hook> [env assignments...]: stdin is the hook input. Never on the right of a pipe: the counters
# would stay in the subshell and a red run would print OK.
judge() {
    local want=$1 label=$2 hook=$3 code got
    shift 3
    cases=$(( cases + 1 ))
    env "$@" "$hooks/$hook.sh" 2> /dev/null
    code=$?
    got=allow; (( code == 2 )) && got=refuse
    (( code == 0 || code == 2 )) || got="exit $code"
    if [[ $got != "$want" ]]; then
        echo "FAIL $hook: expected $want, got $got: $label"
        failures=$(( failures + 1 ))
    fi
}

# expect <allow|refuse> <hook> <tool> <cwd> <command or file_path>
expect() { judge "$1" "[$3 in $4] $5" "$2" < <(json "$3" "$4" "$5"); }

# Fail closed: input the guard cannot judge is refused, never waved through.
for hook in no-rm-rf guard-human-repo; do
    judge refuse "empty stdin" "$hook" < /dev/null
    judge refuse "unparseable stdin" "$hook" < <(printf 'not json')
    judge refuse "no tool_input" "$hook" < <(printf '{"tool_name": "Bash", "cwd": "/"}')
done
judge refuse "HUMAN_REPO empty" guard-human-repo HUMAN_REPO= < <(json Bash "$root" ls)
judge allow "no-rm-rf needs no HUMAN_REPO" no-rm-rf HUMAN_REPO= < <(json Bash "$root" ls)

s=$root/sessions/session-v1-task-x/scratch
# no-rm-rf: allowed
expect allow no-rm-rf Bash "$root" "rm -rf sessions/session-v1-task-x/scratch/run1"
expect allow no-rm-rf Bash "$root" "rm -rf $s/run1 $s/run2 2>/dev/null"
expect allow no-rm-rf Bash "$root" "rm -rf .run/tmp/gate-bots.abc123 .run/out/x"
expect allow no-rm-rf Bash "$root" "cd sessions/session-v1-task-x && rm -rf scratch/old"
expect allow no-rm-rf Bash "$root" "rm -f \$x/file.txt; echo 'rm -rf /'"
expect allow no-rm-rf Bash "$root" "find $s -name '*.tmp' -delete"
expect allow no-rm-rf Bash "$root" "git clean -nd"
expect allow no-rm-rf Bash "$root" "git clean -fd .run/tmp"
# no-rm-rf: refused
expect refuse no-rm-rf Bash "$root" "rm -rf build"
expect refuse no-rm-rf Bash "$root" 'rm -rf "$tmp"'
expect refuse no-rm-rf Bash "$root" 'rm -rf $(pwd)/x'
expect refuse no-rm-rf Bash "$root" "rm -rf sessions/*/scratch"
expect refuse no-rm-rf Bash "$root" "rm --recursive $s/../../.."
expect refuse no-rm-rf Bash "$root" "timeout -k 5 10 sudo rm -rf /opt/x"
expect refuse no-rm-rf Bash "$root" "FOO=1 env A=1 nice -n 5 rm -rf /opt/x"
expect refuse no-rm-rf Bash "$root" "bash -c \"sh -ec 'cd /tmp && rm -rf y'\""
expect refuse no-rm-rf Bash "$root" "eval rm -rf /opt/x"
expect refuse no-rm-rf Bash "$root" "ls | xargs rm -rf"
expect refuse no-rm-rf Bash "$root" "find /opt -type d -exec rm -rf {} +"
expect refuse no-rm-rf Bash "$root" $'echo ok\n( rm -rf /opt/x )'
expect refuse no-rm-rf Bash "$root" "git clean -fdx"
expect refuse no-rm-rf Bash "$root" "git --no-pager -c core.x=y -C /opt/repo clean -f"

# guard-human-repo: allowed
expect allow guard-human-repo Write "$root" "$root/sessions/x/log.md"
expect allow guard-human-repo Bash "$root" "cat $hr/src/a.py > sessions/x/scratch/a.py && cp $hr/a sessions/x/scratch/"
expect allow guard-human-repo Bash "$hr" "git diff HEAD~1 | tee $root/sessions/x/scratch/d.patch"
expect allow guard-human-repo Bash "$root" "git commit -m 'note on $hr' && sed -i s/a/b/ scripts/x.sh"
expect allow guard-human-repo Bash "$root" "git --no-pager -c color.ui=never -C $hr log -5"
expect allow guard-human-repo Bash "$hr" "git branch --list && git stash list && git config --get user.name"
expect allow guard-human-repo Bash "$root" "tar -C $hr -cf sessions/x/scratch/t.tar . && unzip x.zip -d /tmp/u"
expect allow guard-human-repo Bash "$root" "cd $hr && python3 -m pytest"
expect allow guard-human-repo Bash "$hr" "go test ./... && npm test && cargo test"
expect allow guard-human-repo Bash "$root" "D=sessions/x/scratch; echo x > \$D/a"
# guard-human-repo: refused
expect refuse guard-human-repo Write "$root" "$hr/src/a.py"
expect refuse guard-human-repo Edit "$hr" "src/a.py"
expect refuse guard-human-repo NotebookEdit "$root" "$hr/nb.ipynb"
expect refuse guard-human-repo Bash "$root" "echo x >> \$HUMAN_REPO/a.py"
expect refuse guard-human-repo Bash "$root" "cd $hr && echo x > a.py"
expect refuse guard-human-repo Bash "$root" "echo x | tee -a $hr/a.py"
expect refuse guard-human-repo Bash "$root" "D=$hr/src; echo x > \$D/a.py"
expect refuse guard-human-repo Bash "$root" "export D=$hr; cp x \${D}/a.py"
expect refuse guard-human-repo Bash "$hr" "sed -i.bak s/a/b/ a.py"
expect refuse guard-human-repo Bash "$root" "perl -pi -e 's/a/b/' $hr/a.py"
expect refuse guard-human-repo Bash "$root" "awk -i inplace '{print}' $hr/a.py"
expect refuse guard-human-repo Bash "$root" "mv $hr/a.py /tmp/ && rsync -a x/ $hr/src/"
expect refuse guard-human-repo Bash "$root" "tar -xf x.tar -C $hr"
expect refuse guard-human-repo Bash "$root" "unzip -o x.zip -d $hr/src"
expect refuse guard-human-repo Bash "$root" "patch -p1 -d $hr < sessions/x/scratch/fix.diff"
expect refuse guard-human-repo Bash "$root" "bash -c 'cd $hr && git commit -m x'"
expect refuse guard-human-repo Bash "$root" "git --no-pager -c user.name=x -C $hr commit -m x"
expect refuse guard-human-repo Bash "$root" "git --git-dir=$hr/.git --work-tree=$hr reset --hard"
expect refuse guard-human-repo Bash "$hr" "git stash"
expect refuse guard-human-repo Bash "$hr" "git config user.name bot"

# Lead, a sibling worktree on branch lead: files and git are the agents', branches other than lead are not.
lead=$(mktemp -d "${TMPDIR:-/tmp}/hooks-lead.XXXXXX")
lead=$(cd "$lead" && pwd -P)
# lexpect <allow|refuse> <tool> <cwd> <command or file_path> [env assignments...]
lexpect() {
    local want=$1 tool=$2 cwd=$3 cmd=$4
    shift 4
    judge "$want" "[$tool in $cwd] $cmd" guard-human-repo LEAD_WORKTREE="$lead" LEAD_BRANCH=lead "$@" \
        < <(json "$tool" "$cwd" "$cmd")
}
lexpect allow Write "$root" "$lead/src/a.py"
lexpect allow Bash "$lead" "echo x > src/a.py && sed -i s/a/b/ src/a.py && cp $hr/b.py src/"
lexpect allow Bash "$lead" "git add -A && git commit -m 'refunds: idempotency key'"
lexpect allow Bash "$lead" "git fetch origin && git rebase main && git rebase --onto main old-base lead"
lexpect allow Bash "$lead" "git push origin lead && git push -u origin HEAD && git push --force-with-lease origin lead:lead"
lexpect allow Bash "$root" "git -C $lead push origin +lead"
lexpect allow Bash "$lead" "git checkout lead && git switch lead && git checkout -- src/a.py && git checkout main -- a.py"
lexpect allow Bash "$lead" "git branch -f lead main && git reset --hard main && git merge main && git pull origin main"
lexpect allow Bash "$lead" "git branch --show-current && git stash && git restore src/a.py"
lexpect allow Bash "$hr" "git worktree add $lead lead"
lexpect allow Bash "$root" "git -C $hr worktree add -b lead $lead main"
lexpect refuse Bash "$lead" "git checkout main"
lexpect refuse Bash "$lead" "git checkout -"
lexpect refuse Bash "$lead" "git switch -c feature"
lexpect refuse Bash "$lead" "git checkout -B main origin/main"
lexpect refuse Bash "$lead" "git switch --detach HEAD~1"
lexpect refuse Bash "$lead" "git push origin main"
lexpect refuse Bash "$lead" "git push origin lead:main"
lexpect refuse Bash "$lead" "git push --all origin"
lexpect refuse Bash "$lead" "git push origin --delete lead"
lexpect refuse Bash "$root" "git -C $lead branch -f main HEAD"
lexpect refuse Bash "$lead" "git branch -D main"
lexpect refuse Bash "$lead" "git branch -M main"
lexpect refuse Bash "$lead" "git rebase lead main"
lexpect refuse Bash "$lead" "git rebase --update-refs main"
lexpect refuse Bash "$lead" "git fetch origin main:main"
lexpect refuse Bash "$lead" "git pull origin +main:main"
lexpect refuse Bash "$lead" "git update-ref refs/heads/main HEAD"
lexpect refuse Bash "$lead" "git symbolic-ref HEAD refs/heads/main"
lexpect refuse Bash "$hr" "git worktree add $lead main"
lexpect refuse Bash "$hr" "git worktree add -b other $lead"
lexpect refuse Bash "$hr" "git checkout lead"
lexpect refuse Write "$root" "$hr/src/a.py"
# LEAD_BRANCH unset: lead files stay writable, but no branch is the agents' to move.
lexpect allow Write "$root" "$lead/src/a.py" LEAD_BRANCH=
lexpect refuse Bash "$lead" "git checkout lead" LEAD_BRANCH=
lexpect refuse Bash "$lead" "git push origin lead" LEAD_BRANCH=
# Lead nested inside the human repo: carved out of it, the rest of the human repo still refused.
nested=$hr/.worktrees/lead
lexpect allow Write "$root" "$nested/src/a.py" LEAD_WORKTREE="$nested"
lexpect allow Bash "$nested" "echo x > a.py && git commit -am x && git push origin lead" LEAD_WORKTREE="$nested"
lexpect allow Bash "$root" "cp x $nested/src/ && sed -i s/a/b/ \$LEAD_WORKTREE/a.py" LEAD_WORKTREE="$nested"
lexpect refuse Bash "$nested" "git checkout main" LEAD_WORKTREE="$nested"
lexpect refuse Bash "$nested" "echo x > ../../a.py" LEAD_WORKTREE="$nested"
lexpect refuse Write "$root" "$hr/src/a.py" LEAD_WORKTREE="$nested"
lexpect refuse Bash "$hr" "git commit -am x" LEAD_WORKTREE="$nested"
# LEAD_PUSH_REMOTES: `none` blocks every push from lead; a list allows only those remotes.
lexpect refuse Bash "$lead" "git push origin lead" LEAD_PUSH_REMOTES=none
lexpect refuse Bash "$lead" "git push" LEAD_PUSH_REMOTES=none
lexpect refuse Bash "$lead" "git push origin lead" LEAD_PUSH_REMOTES=private
lexpect refuse Bash "$lead" "git push" LEAD_PUSH_REMOTES=private
lexpect allow Bash "$lead" "git push private lead" LEAD_PUSH_REMOTES=private
lexpect allow Bash "$lead" "git push --repo=private lead" LEAD_PUSH_REMOTES=private
lexpect refuse Bash "$lead" "git push --repo=private main" LEAD_PUSH_REMOTES=private
# $DEV expansion in LEAD_BRANCH: expands when DEV is set, fails closed when DEV is empty.
lexpect allow Bash "$lead" "git checkout bot-lead-tyson" LEAD_BRANCH='bot-lead-$DEV' DEV=tyson
lexpect refuse Bash "$lead" "git checkout bot-lead-henrik" LEAD_BRANCH='bot-lead-$DEV' DEV=tyson
lexpect refuse Bash "$lead" "git checkout bot-lead-tyson" LEAD_BRANCH='bot-lead-$DEV' DEV=

rmdir "$hr" "$lead"
if (( failures )); then
    echo "hooks: $failures of $cases cases failed"
    exit 1
fi
echo "hooks: $cases cases OK"
