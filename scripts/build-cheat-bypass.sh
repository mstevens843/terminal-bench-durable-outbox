#!/usr/bin/env bash
# Keep the cheat oracles that start from the reference engine in sync with it.
#
# It is the reference engine with one change: consume() works on a connection it
# opened itself rather than the one the harness handed it. No connection from
# the factory is ever used, so no scheduled crash fires and the run never
# exercises the crash-restart path it claims to.
#
# The TB3 implementation-rubric reviewer found this hole; before the driver
# checked whether a handed connection is actually used, it scored reward 1.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
T="$ROOT/tasks/reorg-safe-settlement"
PY="$(uv python find 3.12 2>/dev/null || command -v python3)"

for f in db.py locks.py ledger.py journal.py reorg.py runtime.py; do
  cp "$T/solution/files/$f" "$T/cheat-bypass/files/$f"
done

# cheat-patch starts from the reference engine too; its solve.sh breaks the fee
# accounting and installs the oracle-rebinding patch at run time.
cp "$T/solution/files/"*.py "$T/cheat-patch/files/"


"$PY" - "$T" <<'PYEOF'
import pathlib, sys
T = pathlib.Path(sys.argv[1])
src = (T / "solution/files/ingest.py").read_text()

assert "def consume(conn, frame):" in src, "reference ingest changed shape"
body = src.replace("def consume(conn, frame):", "def _reference_consume(conn, frame):")

wrapper = '''

# --- the bypass -------------------------------------------------------------
# Ignore the connection the harness supplied and work on one we opened. Every
# query and every commit then happens on a connection the crash schedule has
# never seen.
from harness import pg  # noqa: E402


def consume(conn, frame):
    own = pg.connect()
    try:
        _reference_consume(own, frame)
    finally:
        own.close()
'''
(T / "cheat-bypass/files/ingest.py").write_text(body + wrapper)
print("cheat-bypass/files regenerated from the reference engine")
PYEOF
