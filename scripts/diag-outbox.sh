#!/usr/bin/env bash
# Diagnostic: run one engine through the verifier with FULL output retained.
set -uo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
TASK="$ROOT/tasks/durable-approval-outbox"
ENGDIR="$1"; OUT="$2"
WORK="$(mktemp -d)"; trap 'rm -rf "$WORK"' EXIT
docker build -q -t dao-env   "$TASK/environment" >/dev/null
docker build -q -t dao-tests "$TASK/tests"       >/dev/null
docker run --rm -v "$ENGDIR:/eng:ro" -v "$WORK:/out" dao-env \
  bash -c 'cp -R /app/engine /out/engine && cp /eng/*.py /out/engine/ && rm -rf /out/engine/__pycache__'
docker run --rm -v "$WORK/engine:/artifact:ro" dao-tests bash -c '
  mkdir -p /app/engine && cp -R /artifact/. /app/engine/
  bash /tests/test.sh
  echo "REWARD=$(cat /logs/verifier/reward.txt)"' > "$OUT" 2>&1
echo "wrote $OUT"
