"""Choose the corrected revoke-after-ACK family.

Selection discipline: the six new points were found against fh-claude-3, so
judging them only on fh-claude-3 is overfitting. Every candidate is therefore
scored against ELEVEN engines, nine of which had no part in selecting it, plus
the reference which must pass everything.

A point is only usable if the withdrawal actually FIRED for the reference too --
otherwise the reference "passes" a scenario that never happened. results/32 threw
out (1009,11,0) for exactly that.
"""
import json
import sys
from pathlib import Path

sys.path[:] = [p for p in sys.path if p not in ("/work", "")]
sys.path.insert(0, "/tests"); sys.path.insert(0, "/app"); sys.path.append("/work")
from fuzz import install, run_one, evaluate      # noqa: E402
from harness import pg, tool                      # noqa: E402

REF = "v2ref"
SUBJECTS = ["fhc3", "fhc2", "fhc1", "opus3b", "opus2", "opus1",
            "codex1", "codex2b", "codex3b", "e1"]
SELECTED_AGAINST = {"fhc3"}

# tag, seed, after_invoke, key_index, n_workers, receipt_after
NEW = [
    ("n1", 1009,  3, 0, 2, 2), ("n2", 1009,  5, 0, 2, 2),
    ("n3", 1009,  8, 0, 2, 2), ("n4", 1021,  8, 0, 2, 2),
    ("n5", 1049,  8, 0, 2, 2), ("n6", 1049, 11, 0, 2, 2),
]
OLD = [
    ("o1", 1009,  8, 7, 2, 4), ("o2", 1021,  5, 0, 2, 2),
    ("o3", 1049, 11, 3, 3, 4), ("o4", 1063,  5, 3, 2, 2),
]


def sched(nw, a, k, rai):
    return {"name": "s", "n_workers": nw, "crashes": [], "unknowns": [],
            "revokes": [{"after_invoke": a, "key_index": k}],
            "receipt_after_invokes": rai}


def run(eng, pts):
    install(f"/work/engines/{eng}")
    out = {}
    for tag, seed, a, k, nw, rai in pts:
        try:
            res, rec = run_one(sched(nw, a, k, rai), seed, 12)
            bad = [c for c, _ in evaluate(res)]
            fired = len(rec.get("revoked") or {}) + len(rec.get("revoked_keys") or {})
            out[tag] = {"checks": bad, "fired": fired}
        except Exception as e:
            out[tag] = {"checks": ["ERR:" + type(e).__name__], "fired": -1}
    return out


def main():
    pg.start_cluster(); tool.ensure_server()
    pts = NEW + OLD
    table = {REF: run(REF, pts)}
    for e in SUBJECTS:
        table[e] = run(e, pts)

    print("=" * 92)
    print("CANDIDATE x ENGINE   ( . pass   A audit_explains   ! other   x mechanism did not fire )")
    hdr = "  %-9s" % "engine"
    for tag, *_ in pts:
        hdr += f"{tag:>5s}"
    print(hdr)
    for e in [REF] + SUBJECTS:
        row = "  %-9s" % e
        for tag, *_ in pts:
            c = table[e][tag]
            if c["fired"] == 0:
                cell = "x"
            elif not c["checks"]:
                cell = "."
            elif c["checks"] == ["audit_explains"]:
                cell = "A"
            else:
                cell = "!"
            row += f"{cell:>5s}"
        print(row)

    print("\n  per-candidate verdict")
    keep = []
    for tag, seed, a, k, nw, rai in pts:
        ref = table[REF][tag]
        ref_ok = (not ref["checks"]) and ref["fired"] > 0
        catches = [e for e in SUBJECTS if table[e][tag]["checks"]]
        blind = [e for e in catches if e not in SELECTED_AGAINST]
        ok = ref_ok and catches
        if ok:
            keep.append((tag, seed, a, k, nw, rai, catches))
        print(f"   {'USABLE' if ok else 'REJECT'} {tag} seed={seed} after={a:2d} key={k} "
              f"nw={nw} rai={rai}  ref={'pass+fired' if ref_ok else ('NOT FIRED' if ref['fired']==0 else ref['checks'])}")
        print(f"          catches {len(catches)}: {catches}")
        print(f"          of which NOT used in selection: {len(blind)}")
    Path("/work/select.json").write_text(json.dumps(
        {"table": table, "points": pts}, indent=1))
    return 0


sys.exit(main())
