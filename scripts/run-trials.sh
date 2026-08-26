#!/usr/bin/env bash
# Standard /run trials at current TB3 CI defaults: 3 trials per agent, both
# agent/model pairs from .github/harbor-run-defaults.yml. All six must fail.
#
#   CLAUDE_CODE_OAUTH_TOKEN must be exported first (claude setup-token).
#   codex must already be logged in (~/.codex/auth.json).
#
#   scripts/run-trials.sh [task-path]
#   TRIALS=1 scripts/run-trials.sh tasks/durable-approval-outbox   # smoke test
#
# WHY THIS SCRIPT LOOKS LIKE THIS
# ------------------------------------------------------------------------
# The previous version called `harbor run` in the FOREGROUND. That is what
# killed runs/dao-claude-1 and runs/dao-claude-2: in both, the container kept
# running and the agent kept working, but the host-side orchestrator died, so
# result.json was written once at launch and never updated (finished_at stayed
# null, n_running_trials stayed 1) and no verdict was ever collected. Neither
# run directory contains an orchestrator.log, which run-trial.sh creates with
# O_CREAT before execvp -- proof they never went through the daemonized path.
#
# Every trial now goes through scripts/run-trial.sh, which double-forks and
# setsid(2)s harbor into its own session so it survives its parent. The whole
# matrix is wrapped in caffeinate(8) because host sleep is a second, independent
# way to orphan a run, and both observed deaths (45m, 26m) are plausible idle
# intervals.
#
# A trial that ends ORPHANED is an infrastructure failure, not a model failure,
# and the assignment does not count it. This script says so out loud rather than
# silently recording a missing verdict.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
TASK="${1:-tasks/reorg-safe-settlement}"
TRIALS="${TRIALS:-3}"
POLL_SECS="${POLL_SECS:-60}"
cd "$ROOT"

# Run-name namespace. Reusing a name that already exists under runs/ is not a
# cosmetic problem: wait_for_trial reads a result.json out of that directory, so
# a leftover run from ANOTHER TASK reports finished_at immediately and the
# matrix marks the trial done before its container has even started. That
# happened once with runs/run-claude-1, left over from reorg-safe-settlement.
# Default the namespace off the branch so two branches cannot collide either.
_BRANCH="$(git rev-parse --abbrev-ref HEAD 2>/dev/null || echo run)"
case "$_BRANCH" in
  frontier-hardening) _DEFAULT_PREFIX=fh ;;
  main)               _DEFAULT_PREFIX=main ;;
  *)                  _DEFAULT_PREFIX="$(printf '%s' "$_BRANCH" | tr -cd 'a-zA-Z0-9-' | cut -c1-12)" ;;
esac
RUN_PREFIX="${RUN_PREFIX:-$_DEFAULT_PREFIX}"

: "${CLAUDE_CODE_OAUTH_TOKEN:?export CLAUDE_CODE_OAUTH_TOKEN (run: claude setup-token)}"

# Keep the machine awake for the whole matrix. Without this a display/idle sleep
# suspends Docker's VM and orphans whatever is in flight.
if [ -z "${_TRIALS_CAFFEINATED:-}" ] && command -v caffeinate >/dev/null 2>&1; then
  export _TRIALS_CAFFEINATED=1
  exec caffeinate -dimsu "$0" "$@"
fi

wait_for_trial() {
  # Block until this run reaches a terminal state. Echoes the verdict.
  #
  # The result path is PINNED. `find -name result.json | head -1` used to pick
  # whichever result.json turned up first anywhere under the run directory,
  # including one belonging to a different task from a previous matrix. Harbor
  # writes the job-level verdict at exactly runs/<job>/<job>/result.json.
  local name="$1" dir="$ROOT/runs/$1" waited=0
  local expected="$ROOT/runs/$1/$1/result.json"
  while true; do
    local result
    result=""
    [ -f "$expected" ] && result="$expected"
    if [ -n "$result" ]; then
      if python3 -c "
import json,sys
d=json.load(open('$result'))
sys.exit(0 if d.get('finished_at') else 1)
" 2>/dev/null; then
        echo "DONE"
        return 0
      fi
    fi
    # Orphan detection: no orchestrator process, but the run never finished.
    if ! pgrep -f "job-name $name" >/dev/null 2>&1; then
      # Give harbor a moment to write result.json on a clean exit.
      sleep 5
      result=""
      [ -f "$expected" ] && result="$expected"
      if [ -n "$result" ] && python3 -c "
import json,sys
d=json.load(open('$result'))
sys.exit(0 if d.get('finished_at') else 1)
" 2>/dev/null; then
        echo "DONE"
        return 0
      fi
      echo "ORPHANED"
      return 1
    fi
    sleep "$POLL_SECS"
    waited=$((waited + POLL_SECS))
    printf '    ... %dm elapsed\n' "$((waited / 60))" >&2
  done
}

report() {
  local name="$1" dir="$ROOT/runs/$1"
  local result="$ROOT/runs/$1/$1/result.json"
  [ -f "$result" ] || { echo "    no result.json at $result"; return; }
  python3 - "$result" <<'PY'
import json, sys
d = json.load(open(sys.argv[1]))
s = d.get("stats", {})
ev = s.get("evals") or {}
print(f"    completed={s.get('n_completed_trials')} "
      f"errored={s.get('n_errored_trials')} "
      f"cost_usd={s.get('cost_usd')}")
if ev:
    print(f"    evals={json.dumps(ev)}")
PY
}

FAILED_INFRA=()

# Refuse to start on a collision rather than discovering it mid-matrix.
_collide=0
for _a in claude codex; do
  for _i in $(seq 1 "$TRIALS"); do
    if [ -e "$ROOT/runs/$RUN_PREFIX-$_a-$_i" ]; then
      echo "COLLISION: runs/$RUN_PREFIX-$_a-$_i already exists" >&2
      _collide=1
    fi
  done
done
if [ "$_collide" -ne 0 ]; then
  echo "Refusing to start. Move those aside or set RUN_PREFIX=<something-unused>." >&2
  exit 1
fi
echo "run namespace: $RUN_PREFIX-{claude,codex}-{1..$TRIALS}"

run_matrix() {
  local agent="$1" model="$2" tag="$3"
  for i in $(seq 1 "$TRIALS"); do
    local name="$tag-$i"
    echo "== $agent / $model / trial $i  ->  runs/$name =="
    scripts/run-trial.sh "$TASK" "$name" "$agent" "$model"
    local verdict
    verdict="$(wait_for_trial "$name")" || true
    if [ "$verdict" = "ORPHANED" ]; then
      echo "    ORPHANED - infrastructure failure, does NOT count as a model failure."
      echo "    Re-run this trial before reporting the matrix."
      FAILED_INFRA+=("$name")
    else
      echo "    $verdict"
      report "$name"
    fi
  done
}

run_matrix claude-code anthropic/claude-opus-5 "$RUN_PREFIX-claude"
run_matrix codex       openai/gpt-5.6-sol      "$RUN_PREFIX-codex"

echo
echo "============================================================"
if [ ${#FAILED_INFRA[@]} -gt 0 ]; then
  echo "INFRASTRUCTURE FAILURES (must be re-run, do not count):"
  printf '  %s\n' "${FAILED_INFRA[@]}"
  exit 1
fi
echo "All $((TRIALS * 2)) trials reached a verdict."
