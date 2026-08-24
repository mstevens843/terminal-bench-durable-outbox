#!/usr/bin/env bash
# Report a detached trial's state without blocking.
#
#   scripts/trial-status.sh <run-name>
#
# Prints one of: RUNNING, DONE (with reward), or ORPHANED (container alive but no
# orchestrator, meaning the run cannot produce a verdict and should be re-run).
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
NAME="${1:?usage: trial-status.sh <run-name>}"
DIR="$ROOT/runs/$NAME"

[ -d "$DIR" ] || { echo "no such run: $NAME"; exit 1; }

ORCH=$(pgrep -f "job-name $NAME" | head -1 || true)
RESULT=$(find "$DIR" -name result.json -maxdepth 3 2>/dev/null | head -1)
CONTAINERS=$(docker ps --format '{{.Names}}' 2>/dev/null | grep -c "$(basename "$NAME")" || true)

if [ -n "$RESULT" ]; then
  python3 - "$RESULT" <<'PY'
import json, sys
d = json.load(open(sys.argv[1]))
s = d.get("stats", {})
fin = d.get("finished_at")
print("state:      ", "DONE" if fin else "RUNNING")
print("completed:  ", s.get("n_completed_trials"), "of", d.get("n_total_trials"))
print("errored:    ", s.get("n_errored_trials"))
ev = s.get("evals") or {}
if ev:
    print("evals:      ", json.dumps(ev))
PY
fi

echo "orchestrator: ${ORCH:-NONE}"
echo "containers:   $CONTAINERS"

if [ -z "${ORCH:-}" ] && [ "$CONTAINERS" -gt 0 ]; then
  echo
  echo "ORPHANED: the agent container is alive but no orchestrator is watching it."
  echo "This run cannot produce a verdict. Re-launch with scripts/run-trial.sh."
fi

LOG="$DIR/orchestrator.log"
[ -f "$LOG" ] && { echo; echo "--- orchestrator log (tail) ---"; tail -5 "$LOG"; }
exit 0
