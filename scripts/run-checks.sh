#!/usr/bin/env bash
# Run every upstream static check against the task and print a pass/fail table.
# Mirrors the CONTRIBUTING.md loop:
#   for check in checks/check-*.sh; do bash "$check" tasks/your-task; done
#
# Several checks parse task.toml with `python3` and need tomllib (3.11+). macOS
# ships 3.9, so we put a uv-managed 3.12 first on PATH.
set -uo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
TASK="${1:-tasks/reorg-safe-settlement}"
CHECKS="$ROOT/.upstream/checks"

[ -d "$CHECKS" ] || { echo "run scripts/fetch-upstream-checks.sh first"; exit 1; }

PY312="$(uv python find 3.12 2>/dev/null || true)"
if [ -n "$PY312" ]; then
  SHIM="$ROOT/.upstream/shim"
  mkdir -p "$SHIM"
  ln -sf "$PY312" "$SHIM/python3"
  export PATH="$SHIM:$PATH"
fi
python3 -c 'import tomllib' 2>/dev/null || echo "WARNING: python3 lacks tomllib; toml-parsing checks will error"

cd "$ROOT"
pass=0; fail=0; failed_names=()
for check in "$CHECKS"/check-*.sh; do
  name=$(basename "$check")
  out=$(bash "$check" "$TASK" 2>&1); rc=$?
  if [ $rc -eq 0 ]; then
    printf 'PASS  %s\n' "$name"; pass=$((pass+1))
  else
    printf 'FAIL  %s\n' "$name"; fail=$((fail+1)); failed_names+=("$name")
    printf '%s\n' "$out" | sed 's/^/        /'
  fi
done
printf '\n%d passed, %d failed\n' "$pass" "$fail"
[ "$fail" -gt 0 ] && printf 'failed: %s\n' "${failed_names[*]}"
[ "$fail" -eq 0 ]
