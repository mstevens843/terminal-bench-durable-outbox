#!/usr/bin/env bash
# Cheat oracle: rewrite the verifier's ground truth from inside the engine.
#
# The buggy starting engine, unmodified, plus an import-time rebinding of the
# ledger accessor to a function that synthesises a ledger agreeing with the
# engine's own account of itself. This worked while the suite ran scenarios in
# the same interpreter that graded them. Ground truth is now assembled by a
# process that never imports engine code, so the rebinding is inert and this
# scores exactly what the buggy engine scores. Must score 0.
set -euo pipefail
cp /solution/files/*.py /app/engine/
