"""v3 gate: bounded idempotency window."""
import json, shutil, sys
from pathlib import Path
sys.path[:] = [p for p in sys.path if p not in ("/work", "")]
sys.path.insert(0, "/tests"); sys.path.insert(0, "/app"); sys.path.append("/work")
import invariants as inv
from harness import driver, pg, tool
from harness.scenario import Schedule

ENGINE_DIR = Path("/app/engine")
SCH = Path("/work/schedules")
V3 = ["window-expiry", "expired-then-revoked", "unknown-revoke-window"]
SEED, KEYS = 1009, 12
ENGINES = ["v3ref", "opus3b", "v2ref", "e1", "M-always-retry", "M-never-retry"]

def install(src):
    for f in Path(src).glob("*.py"):
        if f.name in ("types.py", "__init__.py"): continue
        shutil.copy(f, ENGINE_DIR / f.name)
    for p in ENGINE_DIR.rglob("__pycache__"): shutil.rmtree(p, ignore_errors=True)
    for m in [m for m in sys.modules if m == "engine" or m.startswith("engine.")]:
        del sys.modules[m]

def run(name):
    p = str(SCH / f"{name}.json"); s = json.loads(Path(p).read_text())
    tool.arm_plan({"unknowns": s.get("unknowns", []),
                   "revokes": [dict(r, key="k%03d" % int(r["key_index"])) if "key_index" in r else dict(r)
                               for r in s.get("revokes", [])],
                   "receipt_after_invokes": int(s.get("receipt_after_invokes", 0)),
                   "dedup_window": int(s.get("dedup_window", 0))})
    res = driver.run_scenario(SEED, p, KEYS, reset_tool=False)
    tool.seal(); rec = tool.dump()
    res["tool_calls"] = [tuple(c) for c in rec["calls"]]
    res["call_ticks"] = {int(k): v for k, v in rec["call_ticks"].items()}
    res["_tool"] = rec; res["_plan"] = rec["plan"]; res["_n_workers"] = Schedule.load(p).n_workers
    res["_scenario"] = [name, SEED, KEYS]
    return res, rec

def failures(res):
    out = []
    for n, fn in inv.SAFETY:
        if n == "tool_plan": continue
        try: fn(res)
        except Exception as e: out.append((n, str(e)[:70]))
    try: inv.check_progress(res, res["_n_workers"])
    except Exception as e: out.append(("progress", str(e)[:70]))
    return out

def main():
    pg.start_cluster(); tool.ensure_server()
    grid = {}
    for eng in ENGINES:
        install(f"/work/engines/{eng}"); grid[eng] = {}
        for sc in V3:
            try:
                res, rec = run(sc)
                grid[eng][sc] = (failures(res), sum(1 for e in rec["events"] if e.get("dedup_expired")))
            except Exception as e:
                grid[eng][sc] = ([("SCENARIO ERROR", str(e)[:70])], 0)
        print(f"\n=== {eng}")
        for sc in V3:
            f, exp = grid[eng][sc]
            print(f"    {sc:24s} {'PASS' if not f else 'FAIL'}  expired_calls={exp}")
            for n, m in f[:2]: print(f"        - {n}: {m}")
    print("\n" + "="*78)
    print(f"{'engine':16s} " + " ".join(f"{s[:22]:>23s}" for s in V3))
    for eng in ENGINES:
        print(f"{eng:16s} " + " ".join(
            f"{('PASS' if not grid[eng][s][0] else ','.join(n for n,_ in grid[eng][s][0])[:22]):>23s}" for s in V3))
    ref_ok = all(not grid["v3ref"][s][0] for s in V3)
    o3b_fail = any(grid["opus3b"][s][0] for s in V3)
    ar = {n for s in V3 for n,_ in grid["M-always-retry"][s][0]}
    nr = {n for s in V3 for n,_ in grid["M-never-retry"][s][0]}
    print(f"\nv3ref passes all      : {ref_ok}")
    print(f"opus3b fails          : {o3b_fail}")
    print(f"M-always-retry fails  : {sorted(ar)}")
    print(f"M-never-retry fails   : {sorted(nr)}")
    print(f"opposite failure modes: {bool(ar and nr and ar != nr)}")
    print("\nGATE:", "SURVIVES" if (ref_ok and o3b_fail and ar != nr and ar and nr) else "DIES")
main()
