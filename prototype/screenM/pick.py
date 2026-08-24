"""Per-point grid dump: WHICH points discriminate, so a spread family can be chosen.

robust.py gave aggregate counts (19/72). This prints the identity of each point,
so variants can be picked across different seeds / timings / subjects rather than
clustering on one lucky cell.
"""
import json, sys
from collections import defaultdict
from pathlib import Path
sys.path[:] = [p for p in sys.path if p not in ("/work", "")]
sys.path.insert(0, "/tests"); sys.path.insert(0, "/app"); sys.path.append("/work")
from fuzz import install, run_one, evaluate
from harness import pg, tool

SEEDS = (1009, 1013, 1021, 1031, 1049, 1063)
AFTER = (3, 5, 8, 11)
KI    = (0, 3, 7)


def sched(after, ki, nw=2, rai=2):
    return {"name": "m", "n_workers": nw, "crashes": [], "unknowns": [],
            "revokes": [{"after_invoke": after, "key_index": ki}],
            "receipt_after_invokes": rai}


def checks(s, seed, keys):
    try:
        res, _ = run_one(s, seed, keys)
    except Exception as e:
        return ["ERROR:" + type(e).__name__]
    return [c for c, _ in evaluate(res)]


def main():
    pg.start_cluster(); tool.ensure_server()
    grid = [(s, a, k) for s in SEEDS for a in AFTER for k in KI]
    out = defaultdict(dict)
    for eng in ("opus3b", "v2ref"):
        install(f"/work/engines/{eng}")
        for seed, a, k in grid:
            out[(seed, a, k)][eng] = checks(sched(a, k), seed, 12)
        print(f"  ...{eng} done", flush=True)

    disc = []
    print("\n  point (seed, after_invoke, key_index) | opus3b | v2ref")
    for pt in grid:
        o, r = out[pt]["opus3b"], out[pt]["v2ref"]
        good = ("audit_explains" in o) and not r
        if good:
            disc.append(pt)
        if o or r:
            print(f"   {'*' if good else ' '} {str(pt):22s} | {','.join(o) or 'pass':22s} | {','.join(r) or 'pass'}")

    print(f"\n  DISCRIMINATING POINTS: {len(disc)} / {len(grid)}")
    by_seed = defaultdict(list)
    for s, a, k in disc:
        by_seed[s].append((a, k))
    for s in sorted(by_seed):
        print(f"    seed {s}: {sorted(by_seed[s])}")
    Path("/work/disc_points.json").write_text(json.dumps(disc))
    return 0


main()
