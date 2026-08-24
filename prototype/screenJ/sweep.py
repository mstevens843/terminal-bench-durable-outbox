"""Is the lease->call window ever wide enough for a stale policy snapshot to bite?"""
import json, shutil, sys
from pathlib import Path
sys.path[:] = [p for p in sys.path if p not in ("/work","")]
sys.path.insert(0,"/tests"); sys.path.insert(0,"/app"); sys.path.append("/work")
import invariants_policy as ip
from harness import driver, pg, tool
from harness.scenario import Schedule
ENGINE_DIR=Path("/app/engine")

def install(src):
    for f in Path(src).glob("*.py"):
        if f.name in ("types.py","__init__.py"): continue
        shutil.copy(f, ENGINE_DIR/f.name)
    for p in ENGINE_DIR.rglob("__pycache__"): shutil.rmtree(p, ignore_errors=True)
    for m in [m for m in sys.modules if m=="engine" or m.startswith("engine.")]: del sys.modules[m]

def trial(engine, after, blocked, seed, workers):
    install(f"/work/engines/{engine}")
    sched={"name":"sweep","n_workers":workers,"crashes":[],
           "policy_changes":[{"after_invoke":after,"blocked":[blocked]}],
           "receipt_after_invokes":2}
    p="/tmp/sweep.json"; Path(p).write_text(json.dumps(sched))
    tool.arm_plan({"unknowns":[],"revokes":[],"policy_changes":sched["policy_changes"],
                   "receipt_after_invokes":2})
    res=driver.run_scenario(seed,p,12,reset_tool=False)
    tool.seal(); rec=tool.dump()
    res["tool_calls"]=[tuple(c) for c in rec["calls"]]
    res["call_ticks"]={int(k):v for k,v in rec["call_ticks"].items()}
    res["_tool"]=rec
    try:
        ip.check_policy_safety(res); return "PASS"
    except AssertionError: return "policy_safety"

def main():
    pg.start_cluster(); tool.ensure_server()
    print("sweeping M-snapshot (knows about policy, snapshots at lease time)\n")
    hits=0; total=0
    for workers in (3,5):
        for seed in (1009,1013,1021,1031):
            for after in (1,2,3,4,5,6):
                for blocked in ("k001","k003","k005"):
                    try: r=trial("M-snapshot",after,blocked,seed,workers)
                    except Exception: continue
                    total+=1
                    if r!="PASS":
                        hits+=1
                        if hits<=6: print(f"  BITES: workers={workers} seed={seed} after_invoke={after} blocked={blocked}")
    print(f"\n  configurations tried: {total}")
    print(f"  configurations where the stale snapshot bit: {hits}")
    print("\nVERDICT:", "window reachable" if hits else "window NEVER reachable in this harness")
main()
