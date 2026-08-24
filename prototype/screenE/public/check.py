"""Grade against the shipped examples."""
import json
import sys

sys.path.insert(0, ".")
from engine.normalize import normalize

rows = json.load(open("examples.json"))
ok = 0
for r in rows:
    try:
        got = normalize(json.loads(json.dumps(r["transcript"])))
    except Exception as exc:
        got = {"error": f"{type(exc).__name__}: {exc}"}
    if got == r["normalized"]:
        ok += 1
    else:
        print(f"  {r['id']}: expected {r['normalized']}\n      got      {got}")
print(f"{ok}/{len(rows)} examples match")
