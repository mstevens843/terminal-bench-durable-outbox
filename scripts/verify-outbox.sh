#!/usr/bin/env bash
# Branch-only: reproduce harbor's separate-verifier flow for durable-approval-outbox
# with plain docker. Runs an agent phase, carries only the declared artifact
# (/app/engine/) across, then verifies in a fresh container.
#
#   scripts/verify-outbox.sh                      # nop: agent does nothing
#   scripts/verify-outbox.sh solution             # oracle
#   scripts/verify-outbox.sh cheat-empty-ledger   # cheat oracle 1
#   scripts/verify-outbox.sh cheat-ledger-rebind  # cheat oracle 2
#   scripts/verify-outbox.sh --dir <path>         # any engine directory
set -uo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
TASK="$ROOT/tasks/durable-approval-outbox"
WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT

docker build -q -t dao-env   "$TASK/environment" >/dev/null || exit 1
docker build -q -t dao-tests "$TASK/tests"       >/dev/null || exit 1

if [ "${1:-nop}" = "--dir" ]; then
  # Absolute, or docker treats it as a named volume and silently mounts an
  # empty one -- which makes every scenario error and reads as a 242-failure
  # "result". Resolve and assert instead.
  ENGDIR="$(cd "$2" 2>/dev/null && pwd)" || { echo "no such dir: $2" >&2; exit 1; }
  ls "$ENGDIR"/*.py >/dev/null 2>&1 || { echo "no .py in $ENGDIR" >&2; exit 1; }
  docker run --rm -v "$ENGDIR:/eng:ro" -v "$WORK:/out" dao-env \
    bash -c 'cp -R /app/engine /out/engine && cp /eng/*.py /out/engine/ && rm -rf /out/engine/__pycache__' || exit 1
  [ -f "$WORK/engine/worker.py" ] || { echo "artifact staging failed" >&2; exit 1; }
  LABEL="dir:$(basename "$ENGDIR")"
elif [ "${1:-nop}" = "nop" ]; then
  docker run --rm -v "$WORK:/out" dao-env bash -c 'cp -R /app/engine /out/engine'
  LABEL="nop"
else
  docker run --rm -v "$TASK/$1:/solution:ro" -v "$WORK:/out" dao-env \
    bash -c 'bash /solution/solve.sh && cp -R /app/engine /out/engine'
  LABEL="$1"
fi

echo "== verifying: $LABEL =="
docker run --rm -v "$WORK/engine:/artifact:ro" dao-tests bash -c '
  mkdir -p /app/engine && cp -R /artifact/. /app/engine/
  bash /tests/test.sh
  echo "REWARD=$(cat /logs/verifier/reward.txt)"
' 2>&1 | tail -30
