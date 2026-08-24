"""Candidate C gate: stale policy authority."""
import json, shutil, sys
from pathlib import Path
sys.path[:] = [p for p in sys.path if p not in ("/work","")]
sys.path.insert(0,"/tests"); sys.path.insert(0,"/app"); sys.path.append("/work")
import invariants as inv
import invariants_policy as ip
from harness import driver, pg, tool
from harness.scenario import Schedule

ENGINE_DIR=Path("/app/engine"); SCH=Path("/work/schedules")
SC=["policy-tighten","policy-after-cross","policy-with-doubt","policy-blocks-in-doubt"]
ENGINES=["v3ref","M-stale","M-snapshot","M-strict"]
SEED,KEYS=1009,12

def install(src):
    for f in Path(src).glob("*.py"):
        if f.name in ("types.py","__init__.py"): continue
        shutil.copy(f, ENGINE_DIR/f.name)
    for p in ENGINE_DIR.rglob("__pycache__"): shutil.rmtree(p, ignore_errors=True)
    for m in [m for m in sys.modules if m=="engine" or m.startswith("engine.")]: del sys.modules[m]

def run(name):
    p=str(SCH/f"{name}.json"); s=json.loads(Path(p).read_text())
    tool.arm_plan({"unknowns":s.get("unknowns",[]),"revokes":[dict(r) for r in s.get("revokes",[])],
                   "policy_changes":s.get("policy_changes",[]),
                   "receipt_after_invokes":int(s.get("receipt_after_invokes",0))})
    res=driver.run_scenario(SEED,p,KEYS,reset_tool=False)
    tool.seal(); rec=tool.dump()
    res["tool_calls"]=[tuple(c) for c in rec["calls"]]
    res["call_ticks"]={int(k):v for k,v in rec["call_ticks"].items()}
    res["_tool"]=rec; res["_plan"]=rec["plan"]; res["_n_workers"]=Schedule.load(p).n_workers
    res["_scenario"]=[name,SEED,KEYS]
    return res, rec

def fails(res):
    out=[]
    for n,fn in inv.SAFETY:
        if n in ("tool_plan","expected_executions","completion"): continue
        try: fn(res)
        except Exception as e: out.append((n,str(e)[:60]))
    for n,fn in (("policy_safety",ip.check_policy_safety),("policy_progress",ip.check_policy_progress)):
        try: fn(res)
        except Exception as e: out.append((n,str(e)[:60]))
    try: inv.check_progress(res,res["_n_workers"])
    except Exception as e: out.append(("progress",str(e)[:60]))
    return out

def main():
    pg.start_cluster(); tool.ensure_server()
    grid={}
    for eng in ENGINES:
        install(f"/work/engines/{eng}"); grid[eng]={}
        for sc in SC:
            try:
                res,rec=run(sc); grid[eng][sc]=fails(res)
                if eng=="v3ref": grid.setdefault("_ev",{})[sc]=sum(1 for e in rec["events"] if e["kind"]=="policy_change")
            except Exception as e: grid[eng][sc]=[("ERROR",str(e)[:60])]
        print(f"=== {eng}")
        for sc in SC:
            f=grid[eng][sc]
            print(f"    {sc:22s} {'PASS' if not f else ','.join(n for n,_ in f)[:44]}")
            for n,m in f[:1]: print(f"        {n}: {m}")
    print("\n  policy_change events fired:", grid.get("_ev"))
    print("\n"+"="*76)
    print(f"{'engine':12s} " + " ".join(f"{s[7:][:18]:>19s}" for s in SC))
    for e in ENGINES:
        print(f"{e:12s} " + " ".join(f"{('PASS' if not grid[e][s] else ','.join(n for n,_ in grid[e][s])[:18]):>19s}" for s in SC))
    ref=all(not grid["v3ref"][s] for s in SC)
    st={n for s in SC for n,_ in grid["M-snapshot"][s]}   # the honest bar: knows about policy, still wrong
    sr={n for s in SC for n,_ in grid["M-strict"][s]}
    print(f"\nv3ref passes all       : {ref}")
    print(f"M-stale fails          : {sorted(st)}")
    print(f"M-strict fails         : {sorted(sr)}")
    print(f"opposite failure modes : {bool(st and sr and st!=sr)}")
    print("\nGATE:", "SURVIVES" if (ref and st and sr and st!=sr) else "DIES")
main()
