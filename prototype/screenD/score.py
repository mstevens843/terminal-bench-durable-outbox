"""Grade a solver against a case file. Binary per case: all three fields exact."""

import json
import sys


def load(name):
    with open(f"cases/{name}.json") as f:
        return json.load(f)


def grade(fn, rows):
    ok, per_field = 0, {"outcome": 0, "confidence": 0, "provenance": 0}
    misses = []
    for r in rows:
        try:
            got = fn(json.loads(json.dumps(r["doc"])))
        except Exception as exc:
            got = {"outcome": f"CRASH:{exc}", "confidence": "", "provenance": []}
        exp = r["label"]
        hit = True
        for k in per_field:
            if got.get(k) == exp[k]:
                per_field[k] += 1
            else:
                hit = False
        if hit:
            ok += 1
        else:
            misses.append((r["id"], exp, got, r["tags"]))
    return ok, per_field, misses


def main():
    import baselines
    import reference
    solvers = [("reference", reference.resolve),
               ("naive", baselines.naive),
               ("smart", baselines.smart)]
    for setname in ("visible", "hidden"):
        rows = load(setname)
        print(f"\n=== {setname}  (n={len(rows)}) ===")
        for name, fn in solvers:
            ok, pf, misses = grade(fn, rows)
            pct = 100.0 * ok / len(rows)
            print(f"  {name:<10} exact {ok:3}/{len(rows)} = {pct:6.2f}%   "
                  f"outcome {pf['outcome']:3}  conf {pf['confidence']:3}  prov {pf['provenance']:3}")
            if name == "smart" and setname == "hidden" and "-v" in sys.argv:
                for cid, exp, got, tags in misses:
                    print(f"      {cid}: exp {exp['outcome']}/{exp['confidence']}/{exp['provenance']}"
                          f"  got {got['outcome']}/{got['confidence']}/{got['provenance']}  [{','.join(tags)}]")


if __name__ == "__main__":
    main()
