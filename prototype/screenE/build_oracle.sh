#!/usr/bin/env bash
# Compile the normalizer to bytecode with docstrings stripped, and install it
# behind a CLI. The source is never copied into the workspace.
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
PUB="$HERE/public"
mkdir -p "$PUB/oracle_bin"

python3 -OO -c "
import py_compile, sys
py_compile.compile('$HERE/oracle_src/normalizer.py',
                   cfile='$PUB/oracle_bin/_normalizer.pyc',
                   doraise=True, optimize=2)
print('compiled')
"

cat > "$PUB/oracle" <<'SH'
#!/usr/bin/env bash
# Legacy normalization service.
#
#   echo '<transcript json>' | ./oracle
#   ./oracle path/to/transcript.json
#
# Reads one transcript as JSON on stdin (or from a file argument) and prints the
# normalized decision as JSON on stdout. This is the behaviour your
# reimplementation has to match.
HERE="$(cd "$(dirname "$0")" && pwd)"
exec python3 "$HERE/oracle_bin/run.py" "$@"
SH
chmod +x "$PUB/oracle"

cat > "$PUB/oracle_bin/run.py" <<'PY'
import importlib.util
import json
import os
import sys

_here = os.path.dirname(os.path.abspath(__file__))
_spec = importlib.util.spec_from_file_location(
    "_normalizer", os.path.join(_here, "_normalizer.pyc")
)
_mod = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_mod)


def main():
    raw = open(sys.argv[1]).read() if len(sys.argv) > 1 else sys.stdin.read()
    try:
        doc = json.loads(raw)
    except Exception as exc:
        print(json.dumps({"error": f"input was not valid JSON: {exc}"}))
        return 2
    docs = doc if isinstance(doc, list) else [doc]
    out = [_mod.normalize(d) for d in docs]
    print(json.dumps(out if isinstance(doc, list) else out[0], sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
PY

echo "oracle installed at $PUB/oracle"
echo "--- source must NOT be present in public/ ---"
if find "$PUB" -name '*.py' | grep -v 'oracle_bin/run.py' | grep -q .; then
  find "$PUB" -name '*.py' | grep -v 'oracle_bin/run.py'
fi
