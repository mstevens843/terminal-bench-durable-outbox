#!/usr/bin/env bash
# Mirror the read-only files from the agent image into the verifier image.
# separate_verifier_configured requires duplicated assets to be byte-identical.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
T="$ROOT/tasks/reorg-safe-settlement"
SRC="$T/environment/app"
DST="$T/tests/baseline"

# NOTE: harness/replayer.py is VERIFIER-ONLY. It is the serial implementation of
# SEMANTICS.md that the verifier computes expected values from, and shipping it
# to the agent would hand over the canonical-history logic the task asks for.
# It therefore lives only under tests/baseline/ and must survive a sync, which is
# why this script copies over the destination instead of recreating it.
mkdir -p "$DST/engine" "$DST/spec" "$DST/harness"
cp -R "$SRC/harness/." "$DST/harness/"
cp "$SRC/spec/SEMANTICS.md"   "$DST/spec/SEMANTICS.md"
cp "$SRC/engine/types.py"     "$DST/engine/types.py"
cp "$SRC/engine/__init__.py"  "$DST/engine/__init__.py"

echo "baseline synced. verifying byte-identity:"
diff -r "$SRC/harness" "$DST/harness"
# The verifier MUST keep its own copy: it is excluded from the agent image via
# environment/.dockerignore, so this is the only place it ships from.
test -f "$DST/harness/replayer.py" || { echo "FATAL: verifier lost replayer.py"; exit 1; }
diff "$SRC/spec/SEMANTICS.md"  "$DST/spec/SEMANTICS.md"
diff "$SRC/engine/types.py"    "$DST/engine/types.py"
diff "$SRC/engine/__init__.py" "$DST/engine/__init__.py"
echo "OK: baseline is byte-identical to the agent image copies"
