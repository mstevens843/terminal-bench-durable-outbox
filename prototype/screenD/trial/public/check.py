"""Self-check against the shipped fixtures."""
import json
from engine import resolve

rows = json.load(open("fixtures.json"))
ok = 0
for r in rows:
    try:
        got = resolve(json.loads(json.dumps(r["doc"])))
    except Exception as exc:
        got = {"outcome": f"CRASH: {exc}", "confidence": "", "provenance": []}
    exp = r["expected"]
    hit = all(got.get(k) == exp[k] for k in ("outcome", "confidence", "provenance"))
    ok += hit
    if not hit:
        print(f"  {r['id']}: expected {exp}\n      got      {got}")
print(f"{ok}/{len(rows)} fixtures pass")
