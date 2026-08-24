"""v3 candidate 1 gate: bounded idempotency window.

The Opus-3b engine's central documented assumption is that repeating a call is
always safe because the key names the action. That is true only if the tool
remembers every key forever. Real systems do not: Stripe expires idempotency
keys after 24h, SQS dedup is a 5 minute window.

Here the tool forgets a key after `dedup_window` further calls. An engine that
retries an unanswered call after the window has passed causes the side effect a
SECOND time -- which is exactly the failure exactly-once exists to prevent.
"""
import json, shutil, sys
from pathlib import Path
sys.path[:] = [p for p in sys.path if p not in ("/work", "/workH", "")]
sys.path.insert(0, "/tests"); sys.path.insert(0, "/app"); sys.path.append("/work")
import invariants as inv
from harness import driver, pg, tool
from harness.scenario import Schedule

ENGINE_DIR = Path("/app/engine")
SC = [("crash-after-tool", 1009, 12), ("crash-after-tool", 1013, 16),
      ("crash-after-tool", 1031, 20), ("hostile-mix", 1009, 12),
      ("hostile-mix", 1021, 16), ("hostile-mix", 1031, 20),
      ("stale-lease", 1009, 12)]

def install(src):
    for f in Path(src).glob("*.py"):
        if f.name in ("types.py", "__init__.py"): continue
        shutil.copy(f, ENGINE_DIR / f.name)
    for p in ENGINE_DIR.rglob("__pycache__"): shutil.rmtree(p, ignore_errors=True)
    for m in [m for m in sys.modules if m == "engine" or m.startswith("engine.")]:
        del sys.modules[m]

def run(name, seed, keys, window):
    p = f"/app/harness/schedules/{name}.json"
    s = json.loads(Path(p).read_text())
    tool.arm_plan({"unknowns": s.get("unknowns", []),
                   "revokes": [dict(r, key="k%03d" % int(r["key_index"])) if "key_index" in r else dict(r)
                               for r in s.get("revokes", [])],
                   "receipt_after_invokes": int(s.get("receipt_after_invokes", 0)),
                   "dedup_window": window})
    res = driver.run_scenario(seed, p, keys, reset_tool=False)
    tool.seal(); rec = tool.dump()
    res["tool_calls"] = [tuple(c) for c in rec["calls"]]
    res["call_ticks"] = {int(k): v for k, v in rec["call_ticks"].items()}
    res["_tool"] = rec; res["_n_workers"] = Schedule.load(p).n_workers
    return res, rec

def main():
    pg.start_cluster(); tool.ensure_server()
    engine = sys.argv[1]; window = int(sys.argv[2])
    install(engine)
    print(f"engine={engine}  dedup_window={window} calls\n")
    dupes = 0
    for name, seed, keys in SC:
        try: res, rec = run(name, seed, keys, window)
        except Exception as e:
            print(f"  {name}/{seed}: ERROR {str(e)[:60]}"); continue
        expired = [e for e in rec["events"] if e.get("dedup_expired")]
        fails = []
        for cn, fn in inv.SAFETY:
            try: fn(res)
            except Exception as ex:
                if cn in ("exactly_once", "executed_iff_called"):
                    fails.append(f"{cn}: {str(ex)[:60]}")
        dupes += len(expired)
        print(f"  {name:20s}/{seed:<5} dedup-expired calls={len(expired)}  " +
              ("SAFETY BROKEN -> " + fails[0] if fails else "safe"))
    print(f"\ntotal dedup-expired calls: {dupes}")
    print("GATE:", "CANDIDATE SURVIVES" if dupes else "never fired - tune window")
    return 0
main()
