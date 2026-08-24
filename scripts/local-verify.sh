#!/usr/bin/env bash
# Reproduce harbor's separate-verifier flow with plain docker: run an agent
# phase, carry only the declared artifact across, then verify in a fresh
# container. Useful for fast iteration without spending a harbor run.
#
#   scripts/local-verify.sh            # nop: the agent does nothing
#   scripts/local-verify.sh solution   # oracle
#   scripts/local-verify.sh cheat      # deterministic cheat oracle
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
TASK="$ROOT/tasks/reorg-safe-settlement"
AGENT="${1:-nop}"
WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT

docker build -q -t rss-env   "$TASK/environment" >/dev/null
docker build -q -t rss-tests "$TASK/tests"       >/dev/null

# Agent phase: run solve.sh, then export the declared artifact /app/engine/.
if [ "$AGENT" = "nop" ]; then
  docker run --rm -v "$WORK:/out" rss-env bash -c 'cp -R /app/engine /out/engine'
else
  docker run --rm -v "$TASK/$AGENT:/solution:ro" -v "$WORK:/out" rss-env \
    bash -c 'bash /solution/solve.sh && cp -R /app/engine /out/engine'
fi

# Verifier phase: fresh container, artifact copied in, nothing else crosses.
docker run --rm -v "$WORK/engine:/artifact:ro" rss-tests bash -c '
  mkdir -p /app/engine && cp -R /artifact/. /app/engine/
  bash /tests/test.sh
  echo "REWARD=$(cat /logs/verifier/reward.txt)"
' 2>&1 | tail -25
