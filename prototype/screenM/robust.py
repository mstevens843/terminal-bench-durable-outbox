"""How reliably does the minimal shape discriminate across the parameter space?"""
import json, sys
from collections import Counter
from pathlib import Path
sys.path[:] = [p for p in sys.path if p not in ("/work","")]
sys.path.insert(0,"/tests"); sys.path.insert(0,"/app"); sys.path.append("/work")
from fuzz import install, run_one, evaluate
from harness import pg, tool

def checks(s, seed, keys):
    try: res,_ = run_one(s, seed, keys)
    except Exception as e: return ["ERROR"]
    return [c for c,_ in evaluate(res)]

def main():
    pg.start_cluster(); tool.ensure_server()
    grid=[]
    for seed in (1009,1013,1021,1031,1049,1063):
        for after in (3,5,8,11):
            for ki in (0,3,7):
                grid.append((seed,after,ki))
    res={}
    for eng in ("opus3b","v2ref","opus2","opus1","e1"):
        install(f"/work/engines/{eng}")
        tal=Counter(); ae=0
        for seed,after,ki in grid:
            s={"name":"m","n_workers":2,"crashes":[],"unknowns":[],
               "revokes":[{"after_invoke":after,"key_index":ki}],"receipt_after_invokes":2}
            c=checks(s,seed,12)
            tal["fail" if c else "pass"]+=1
            if "audit_explains" in c: ae+=1
        res[eng]=(tal,ae)
        print(f"  {eng:8s} pass={tal['pass']:3d} fail={tal['fail']:3d}  audit_explains={ae:3d} / {len(grid)}")
    print(f"\n  grid size: {len(grid)} (seed x after_invoke x key_index)")
    d=res["opus3b"][1]; r=res["v2ref"][1]
    print(f"  opus3b audit_explains rate : {d/len(grid):.0%}")
    print(f"  v2ref  audit_explains rate : {r/len(grid):.0%}")
    print("\n  DISCRIMINATES:", d>0 and r==0)
    return 0
main()
