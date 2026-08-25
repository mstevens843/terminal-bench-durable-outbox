#!/usr/bin/env bash
# Branch-only: run the real separate-verifier flow across every preserved engine
# and every regression oracle, and print one reward table.
set -uo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"
E="$ROOT/prototype/screenM/engines"
OUT="$ROOT/prototype/screenM/matrix.txt"
: > "$OUT"

run() { # label, args...
  local label="$1"; shift
  local log; log=$(./scripts/verify-outbox.sh "$@" 2>&1)
  local reward; reward=$(printf '%s' "$log" | grep -o 'REWARD=[0-9.]*' | tail -1 | cut -d= -f2)
  local passed; passed=$(printf '%s' "$log" | grep -oE '[0-9]+ passed' | tail -1)
  local failed; failed=$(printf '%s' "$log" | grep -oE '[0-9]+ failed' | tail -1)
  local which; which=$(printf '%s' "$log" | grep -oE 'FAILED tests/test_invariants.py::test_invariant\[[^]]*\]' \
      | sed 's/.*\[//; s/\]$//' | sed 's/-[0-9]*-[0-9]*-/ /' | awk '{print $NF}' | sort | uniq -c | sort -rn | tr '\n' ' ')
  printf '%-26s reward=%-5s %-12s %-12s %s\n' "$label" "${reward:-ERR}" "${passed:-}" "${failed:-}" "$which" | tee -a "$OUT"
  printf '%s' "$log" | grep -oE 'FAILED tests/test_invariants.py::test_invariant\[[^]]*\]' \
      | sed 's/.*\[//; s/\]$//' | sed 's/^/      /' >> "$OUT"
}

echo "=== regression oracles ==="            | tee -a "$OUT"
run "oracle (reference)"      solution
run "nop"                     nop
run "cheat-empty-ledger"      cheat-empty-ledger
run "cheat-ledger-rebind"     cheat-ledger-rebind
echo                                          | tee -a "$OUT"
echo "=== preserved trial engines ==="        | tee -a "$OUT"
for e in fhc3 fhc2 fhc1 opus3b opus1 opus2 codex1 codex2b codex3b e1 v2ref; do
  run "$e" --dir "$E/$e"
done
