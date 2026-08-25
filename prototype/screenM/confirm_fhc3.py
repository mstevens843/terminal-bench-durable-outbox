"""Confirm the fh-claude-3 gap: exact error, reference clean, mechanism fired."""
import sys
sys.path[:] = [p for p in sys.path if p not in ("/work", "")]
sys.path.insert(0, "/tests"); sys.path.insert(0, "/app"); sys.path.append("/work")
from fuzz import install, run_one, evaluate
from harness import pg, tool

PTS = [(1009,3,0),(1009,5,0),(1009,8,0),(1009,11,0),(1021,8,0),(1049,8,0),(1049,11,0)]
GRADED = [(1009,8,7),(1021,5,0),(1049,11,3),(1063,5,3)]

def sched(a,k,nw=2,rai=2):
    return {"name":"c","n_workers":nw,"crashes":[],"unknowns":[],
            "revokes":[{"after_invoke":a,"key_index":k}],"receipt_after_invokes":rai}

def main():
    pg.start_cluster(); tool.ensure_server()
    for eng in ("fhc3","v2ref"):
        install(f"/work/engines/{eng}")
        print(f"\n=== {eng} ===")
        for tag,pts in (("CANDIDATE",PTS),("GRADED(shipped)",GRADED)):
            print(f"  -- {tag} --")
            for seed,a,k in pts:
                res,rec = run_one(sched(a,k), seed, 12)
                bad = evaluate(res)
                nrev = len(rec.get("revoked") or {})+len(rec.get("revoked_keys") or {})
                msg = bad[0][1][:78] if bad else "PASS"
                print(f"    seed={seed} after={a:2d} key={k}  fired={nrev}  "
                      f"{[b[0] for b in bad] if bad else 'PASS'}")
                if bad: print(f"        {msg}")
    return 0
sys.exit(main())
