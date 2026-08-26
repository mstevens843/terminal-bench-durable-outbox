"""Exactly which actions did cc267-claude-1 leave unfinished, and in what state."""
import json, sys
sys.path[:] = [p for p in sys.path if p not in ("/work", "")]
sys.path.insert(0, "/tests"); sys.path.insert(0, "/app"); sys.path.append("/work")
from fuzz import install, run_one, evaluate
from harness import pg, tool
from pathlib import Path

CASES = [("crash-after-tool", 1013, 16), ("hostile-mix", 1009, 12)]

def load(name):
    for d in ("/tests/schedules", "/app/harness/schedules"):
        p = Path(d)/f"{name}.json"
        if p.exists(): return json.loads(p.read_text())
    raise FileNotFoundError(name)

def main():
    pg.start_cluster(); tool.ensure_server()
    for eng in ("cc1", "v2ref"):
        install(f"/work/engines/{eng}")
        print(f"\n=== {eng} ===")
        for name, seed, keys in CASES:
            res, rec = run_one(load(name), seed, keys)
            bad = evaluate(res)
            stuck = [(a[0], a[1], a[3]) for a in res["actions"]
                     if a[3] not in ("ACKED", "REVOKED")]
            print(f"  {name}/{seed}/{keys}: {[b[0] for b in bad] or 'PASS'}")
            print(f"     actions={len(res['actions'])} steps={res['steps']} "
                  f"rebuilds={res.get('rebuilds')} crashes_fired={res.get('crash_points_fired')}")
            if stuck:
                print(f"     STUCK -> {stuck}")
            for n_, m in bad:
                if n_ == "completion": print(f"     {m}")
    return 0
sys.exit(main())
