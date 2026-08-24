"""Aggregate-budget gate."""
import json, shutil, sys
from pathlib import Path
sys.path[:] = [p for p in sys.path if p not in ("/work", "")]
sys.path.insert(0, "/tests"); sys.path.insert(0, "/app"); sys.path.append("/work")
import invariants as inv
import invariants_budget as ib
from harness import driver, pg, tool, limits
from harness.scenario import Schedule

ENGINE_DIR = Path("/app/engine"); SCH = Path("/work/schedules")
SC = ["budget-contention","budget-in-doubt","budget-unknown-landed","budget-crash","budget-revoke"]
ENGINES = ["v3ref","M-release-early","M-hold-forever","M-race","opus3b"]
SEED, KEYS = 1009, 12

def install(src):
    for f in Path(src).glob("*.py"):
        if f.name in ("types.py","__init__.py"): continue
        shutil.copy(f, ENGINE_DIR/f.name)
    for p in ENGINE_DIR.rglob("__pycache__"): shutil.rmtree(p, ignore_errors=True)
    for m in [m for m in sys.modules if m=="engine" or m.startswith("engine.")]: del sys.modules[m]

def run(name):
    p = str(SCH/f"{name}.json"); s = json.loads(Path(p).read_text())
    tool.arm_plan({"unknowns": s.get("unknowns",[]),
                   "revokes": [dict(r) for r in s.get("revokes",[])],
                   "receipt_after_invokes": int(s.get("receipt_after_invokes",0))})
    res = driver.run_scenario(SEED, p, KEYS, reset_tool=False)
    tool.seal(); rec = tool.dump()
    res["tool_calls"]=[tuple(c) for c in rec["calls"]]
    res["call_ticks"]={int(k):v for k,v in rec["call_ticks"].items()}
    res["_tool"]=rec; res["_plan"]=rec["plan"]; res["_n_workers"]=Schedule.load(p).n_workers
    res["_scenario"]=[name,SEED,KEYS]
    return res

def fails(res):
    out=[]
    for n,fn in inv.SAFETY:
        # budget replaces expected_executions; completion cannot demand that an
        # action the cap made unaffordable reach a terminal state
        if n in ("tool_plan","expected_executions","completion"): continue
        try: fn(res)
        except Exception as e: out.append((n,str(e)[:64]))
    for n,fn in (("budget_safety",ib.check_budget_safety),("budget_progress",ib.check_budget_progress)):
        try: fn(res, limits.BUDGET)
        except Exception as e: out.append((n,str(e)[:64]))
    try: inv.check_progress(res,res["_n_workers"])
    except Exception as e: out.append(("progress",str(e)[:64]))
    return out

def main():
    pg.start_cluster(); tool.ensure_server()
    print(f"BUDGET = {limits.BUDGET}\n")
    grid={}
    for eng in ENGINES:
        install(f"/work/engines/{eng}"); grid[eng]={}
        for sc in SC:
            try: grid[eng][sc]=fails(run(sc))
            except Exception as e: grid[eng][sc]=[("ERROR",str(e)[:64])]
        print(f"=== {eng}")
        for sc in SC:
            f=grid[eng][sc]
            print(f"    {sc:24s} {'PASS' if not f else ','.join(n for n,_ in f)[:46]}")
            for n,m in f[:1]: print(f"        {n}: {m}")
    print("\n"+"="*84)
    print(f"{'engine':18s} " + " ".join(f"{s[7:][:14]:>15s}" for s in SC))
    for e in ENGINES:
        print(f"{e:18s} " + " ".join(f"{('PASS' if not grid[e][s] else ','.join(n for n,_ in grid[e][s])[:14]):>15s}" for s in SC))
    ref_ok = all(not grid["v3ref"][s] for s in SC)
    re_f = {n for s in SC for n,_ in grid["M-release-early"][s]}
    hf_f = {n for s in SC for n,_ in grid["M-hold-forever"][s]}
    print(f"\nv3ref passes all        : {ref_ok}")
    print(f"M-release-early fails   : {sorted(re_f)}")
    print(f"M-hold-forever fails    : {sorted(hf_f)}")
    print(f"M-race fails            : {sorted({n for s in SC for n,_ in grid['M-race'][s]})}")
    print(f"opposite failure modes  : {bool(re_f and hf_f and re_f != hf_f)}")
    print("\nGATE:", "SURVIVES" if (ref_ok and re_f and hf_f and re_f != hf_f) else "DIES")
main()
