#!/usr/bin/env bash
# Create the next session folder with its skeleton.
#
#   scripts/new-session.sh <mode> <slug>
#
# Modes (AGENTS.md): task spike tend closeoff. N is the highest existing session-vN plus one, picked and claimed under
# the same lock new-id.sh takes (lib/alloc.sh), so two sessions started together never share an N. Writes goal.md,
# log.md, human.md, report.md, scraps.md, findings/, briefs/, reviews/ and scratch/ (gitignored). A task goal carries
# ## Simplest alternative and ## Harness impact on top of the shared headings. A spike also gets
# spikes/<session>/README.md: research code lives and is tracked there, its build output never is. Prints the folder.
set -euo pipefail

# shellcheck source=lib/env.sh
source "$(dirname "$0")/lib/env.sh"
# shellcheck source=lib/alloc.sh
source "$(dirname "$0")/lib/alloc.sh"
modes=(task spike tend closeoff)
(( $# == 2 )) || { sed -n 4p "$0" >&2; exit 2; }
mode=$1 slug=$2
[[ " ${modes[*]} " == *" $mode "* ]] || { echo "new-session: mode must be one of: ${modes[*]}" >&2; exit 2; }
[[ $slug =~ ^[a-z0-9][a-z0-9-]*$ ]] || { echo "new-session: slug must be lower-case words joined by -" >&2; exit 2; }
if [[ ! -d $HUMAN_REPO ]]; then
    echo "new-session: WARNING: HUMAN_REPO $HUMAN_REPO does not exist. Nothing in this session can build or test the" >&2
    echo "new-session: WARNING: product until project.env points at it." >&2
fi

sessions=$ROOT/sessions
mkdir -p "$sessions"
take_lock "$sessions" || exit 1
n=$(( $(highest_number "$sessions" 'session-v#-*') + 1 ))
name=session-v$n-$mode-$slug
dir=$sessions/$name
mkdir "$dir"
mkdir "$dir/findings" "$dir/briefs" "$dir/reviews" "$dir/scratch"
# A task goal commits to a mechanism. Past plain weight, scripts/goal-lint.py refuses it until Simplest alternative
# names the simplest design inside the walls, with a measured number and the file that measured it. Harness impact
# lists the harnesses, coverage rows and vocab rows the change must extend.
task_only=
if [[ $mode == task ]]; then task_only=$'\n## Simplest alternative\n\n## Harness impact\n'; fi
cat > "$dir/goal.md" <<GOAL
# Goal: $slug

## Ask

## Acceptance

## Delta

## Weight
$task_only
## Builds on
GOAL
echo "# Log: session-v$n" > "$dir/log.md"
echo "# Human: session-v$n" > "$dir/human.md"
echo "# Report: session-v$n" > "$dir/report.md"
echo "# Scraps: session-v$n" > "$dir/scraps.md"

if [[ $mode == spike ]]; then
    spike=$ROOT/spikes/$name
    mkdir -p "$spike"
    cat > "$spike/README.md" <<SPIKE
# Spike: $slug

## Question

## Answer

## Evidence

## Decisions
SPIKE
fi
echo "$dir"
