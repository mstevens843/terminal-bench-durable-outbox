"""key_index=0 is the reliable trigger, but a family that is all (nw=2, rai=2)
is one narrow configuration. Vary the OTHER axes and keep only variants that
still discriminate, so the family is not a single point repeated six times."""
import sys
sys.path[:] = [p for p in sys.path if p not in ("/work", "")]
sys.path.insert(0, "/tests"); sys.path.insert(0, "/app"); sys.path.append("/work")
from fuzz import install, run_one, evaluate
from harness import pg, tool

REF = "v2ref"
SUBJ = ["fhc3", "fhc2", "opus3b", "opus2", "codex1", "codex2b", "codex3b"]
BASE = [(1009, 3), (1009, 5), (1009, 8), (1021, 8), (1049, 8), (1049, 11)]
VAR = [(2, 0), (2, 2), (2, 4), (3, 2), (3, 4), (4, 2)]


def sched(nw, a, rai):
    return {"name": "s", "n_workers": nw, "crashes": [], "unknowns": [],
            "revokes": [{"after_invoke": a, "key_index": 0}],
            "receipt_after_invokes": rai}


def main():
    pg.start_cluster(); tool.ensure_server()
    cells = [(seed, a, nw, rai) for seed, a in BASE for nw, rai in VAR]
    res = {}
    for eng in [REF] + SUBJ:
        install(f"/work/engines/{eng}")
        r = {}
        for seed, a, nw, rai in cells:
            try:
                out, rec = run_one(sched(nw, a, rai), seed, 12)
                r[(seed, a, nw, rai)] = ([c for c, _ in evaluate(out)],
                                         len(rec.get("revoked") or {}) + len(rec.get("revoked_keys") or {}))
            except Exception as e:
                r[(seed, a, nw, rai)] = (["ERR"], -1)
        res[eng] = r
        print(f"  ...{eng} done", flush=True)

    print("\n  seed after nw rai | ref | #subjects caught | catches")
    good = []
    for c in cells:
        rc, rf = res[REF][c]
        if rc or rf == 0:
            continue
        catch = [e for e in SUBJ if res[e][c][0] and res[e][c][1] > 0]
        if len(catch) >= 6:
            good.append((c, catch))
        print(f"   {c[0]} {c[1]:5d} {c[2]:2d} {c[3]:3d} | pass | {len(catch):2d} | {','.join(catch)}")
    print(f"\n  cells where ref passes+fires AND >=6 subjects caught: {len(good)}/{len(cells)}")
    print("\n  a diversified family (distinct seed/timing/workers/receipt):")
    seen = set(); fam = []
    for c, catch in good:
        kseed, ka, knw, krai = c
        sig = (kseed, knw, krai)
        if kseed in {f[0] for f in fam}: 
            pass
        if (knw, krai) in seen and len(fam) >= 3:
            continue
        seen.add((knw, krai)); fam.append(c)
        if len(fam) == 6: break
    for f in fam: print("   ", f, "-> catches", len(dict(good)[f]))
    return 0


sys.exit(main())
