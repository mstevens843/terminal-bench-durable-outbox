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
