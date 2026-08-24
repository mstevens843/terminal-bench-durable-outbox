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

: "${CLAUDE_CODE_OAUTH_TOKEN:?export CLAUDE_CODE_OAUTH_TOKEN (run: claude setup-token)}"

# Keep the machine awake for the whole matrix. Without this a display/idle sleep
# suspends Docker's VM and orphans whatever is in flight.
if [ -z "${_TRIALS_CAFFEINATED:-}" ] && command -v caffeinate >/dev/null 2>&1; then
  export _TRIALS_CAFFEINATED=1
  exec caffeinate -dimsu "$0" "$@"
fi

wait_for_trial() {
  # Block until this run reaches a terminal state. Echoes the verdict.
  local name="$1" dir="$ROOT/runs/$1" waited=0
  while true; do
    local result
    result="$(find "$dir" -maxdepth 3 -name result.json 2>/dev/null | head -1)"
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
      result="$(find "$dir" -maxdepth 3 -name result.json 2>/dev/null | head -1)"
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
  local result
  result="$(find "$dir" -maxdepth 3 -name result.json 2>/dev/null | head -1)"
  [ -n "$result" ] || { echo "    no result.json"; return; }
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

run_matrix claude-code anthropic/claude-opus-5 run-claude
run_matrix codex       openai/gpt-5.6-sol      run-codex

echo
echo "============================================================"
if [ ${#FAILED_INFRA[@]} -gt 0 ]; then
  echo "INFRASTRUCTURE FAILURES (must be re-run, do not count):"
  printf '  %s\n' "${FAILED_INFRA[@]}"
  exit 1
fi
echo "All $((TRIALS * 2)) trials reached a verdict."
