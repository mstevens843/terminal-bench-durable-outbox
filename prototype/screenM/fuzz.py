"""Search the EXISTING v2 parameter space for a route the solving engine misses.

No new rules, no new spec, no new mechanism. Every schedule generated here is
expressible under the shipped `SEMANTICS.md`; the only thing being varied is the
interleaving, which the instruction already says is not exhausted by the shipped
set:

    "These hold for every seed and schedule the harness can generate, not only
     the ones in /app/harness/schedules/."

The eighteen graded scenarios were hand-picked by intuition, and this project has
measured that intuition to be consistently optimistic. So: fuzz the space and use
the engine Opus actually submitted as the adversary.

Usage:  fuzz.py <n> [seed]
"""
import json
import random
import shutil
import sys
import time
import traceback
from collections import Counter
from pathlib import Path

sys.path[:] = [p for p in sys.path if p not in ("/work", "")]
sys.path.insert(0, "/tests")
sys.path.insert(0, "/app")
sys.path.append("/work")

import invariants as inv  # noqa: E402
from harness import driver, pg, tool  # noqa: E402
from harness.scenario import Schedule  # noqa: E402

ENGINE_DIR = Path("/app/engine")
GEN = Path("/tmp/fuzz-sched.json")
SHAPES = ["serial-clean", "two-workers", "revoke-while-leased",
          "crash-after-lease", "crash-after-tool", "stale-lease", "hostile-mix"]


def install(src):
    for f in Path(src).glob("*.py"):
        if f.name in ("types.py", "__init__.py"):
            continue
        shutil.copy(f, ENGINE_DIR / f.name)
    for p in ENGINE_DIR.rglob("__pycache__"):
        shutil.rmtree(p, ignore_errors=True)
    for m in [m for m in sys.modules if m == "engine" or m.startswith("engine.")]:
        del sys.modules[m]


def gen(rng):
    """One point in the existing grammar."""
    workers = rng.choice([2, 2, 3, 3, 3, 4, 5])
    keys = rng.choice([8, 12, 12, 16, 20])
    seed = rng.choice([1009, 1013, 1021, 1031, 1049, 1063, 1087, 1091])

    crashes = []
    for _ in range(rng.randint(0, 4)):
        crashes.append({"on": rng.choice(["tool", "tool", "commit"]),
                        "nth": rng.randint(1, 12)})
    unknowns = []
    for _ in range(rng.randint(0, 2)):
        unknowns.append({"nth": rng.randint(1, 10),
                         "landed": rng.random() < 0.5,
                         "window": rng.randint(2, 10)})
    revokes = []
    for _ in range(rng.randint(0, 3)):
        if rng.random() < 0.5:
            revokes.append({"after_invoke": rng.randint(1, 10), "target": "caller"})
        else:
            revokes.append({"after_invoke": rng.randint(1, 10),
                            "key_index": rng.randrange(keys)})
    sched = {"name": "fuzz", "n_workers": workers, "crashes": crashes,
             "unknowns": unknowns, "revokes": revokes,
             "receipt_after_invokes": rng.randint(0, 8)}
    return sched, seed, keys


def plan_of(sched):
    return {"unknowns": sched.get("unknowns", []),
            "revokes": [dict(r, key="k%03d" % int(r["key_index"]))
                        if "key_index" in r else dict(r)
                        for r in sched.get("revokes", [])],
            "receipt_after_invokes": int(sched.get("receipt_after_invokes", 0))}


def run_one(sched, seed, keys):
    GEN.write_text(json.dumps(sched))
    tool.arm_plan(plan_of(sched))
    res = driver.run_scenario(seed, str(GEN), keys, reset_tool=False)
    tool.seal()
    rec = tool.dump()
    res["tool_calls"] = [tuple(c) for c in rec["calls"]]
    res["call_ticks"] = {int(k): v for k, v in rec["call_ticks"].items()}
    res["_tool"] = rec
    res["_plan"] = plan_of(sched)
    res["_expected_crashes"] = len(sched.get("crashes") or [])
    res["_n_workers"] = Schedule.load(str(GEN)).n_workers
    res["_scenario"] = ["fuzz", seed, keys]
    return res, rec


def evaluate(res):
    bad = []
    for name, fn in inv.SAFETY:
        try:
            fn(res)
        except Exception as e:
            bad.append((name, str(e)[:90]))
    try:
        inv.check_progress(res, res["_n_workers"])
    except Exception as e:
        bad.append(("progress", str(e)[:90]))
    return bad


def score(engine, sched, seed, keys):
    """-> ('pass'|'fail'|'error', detail). Errors are NOT failures."""
    try:
        res, rec = run_one(sched, seed, keys)
    except Exception as e:
        return "error", [("scenario", f"{type(e).__name__}: {str(e)[:80]}")]
    # the mechanism must have fired before a null result means anything
    fired = {"crashes": res.get("crash_points_fired", 0),
             "unknowns": len(rec.get("unknowns_fired") or []),
             "revokes": len(rec.get("revoked") or {}) + len(rec.get("revoked_keys") or {})}
    bad = evaluate(res)
    return ("fail" if bad else "pass"), bad, fired


def main():
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 50
    master = int(sys.argv[2]) if len(sys.argv) > 2 else 20260824
    rng = random.Random(master)
    pg.start_cluster()
    tool.ensure_server()

    import os
    install("/work/engines/" + os.environ.get("FUZZ_ENGINE","opus3b"))
    tally = Counter()
    fired_tally = Counter()
    hits = []
    t0 = time.time()
    for i in range(n):
        sched, seed, keys = gen(rng)
        out = score(os.environ.get("FUZZ_ENGINE","opus3b"), sched, seed, keys)
        kind, bad = out[0], out[1]
        tally[kind] += 1
        if kind != "error":
            for k, v in out[2].items():
                if v:
                    fired_tally[k] += 1
        if kind == "fail":
            hits.append({"sched": sched, "seed": seed, "keys": keys,
                         "checks": [b[0] for b in bad], "detail": bad[0][1]})
            print(f"  [{i}] SUBJECT FAILS {[b[0] for b in bad]}  seed={seed} keys={keys}")
            print(f"       {json.dumps(sched)}")
        elif kind == "error":
            tally["error"] += 0
        if (i + 1) % 50 == 0:
            el = time.time() - t0
            print(f"  ...{i+1}/{n}  pass={tally['pass']} fail={tally['fail']} "
                  f"error={tally['error']}  {el/(i+1):.1f}s/scenario", flush=True)

    print("\n" + "=" * 74)
    print(f"opus3b over {n} generated schedules")
    print(f"  pass={tally['pass']}  fail={tally['fail']}  error={tally['error']}")
    print(f"  mechanisms fired in: {dict(fired_tally)}")
    Path("/work/hits.json").write_text(json.dumps(hits, indent=1)) if hits else None
    if hits:
        print(f"\n  {len(hits)} candidate schedule(s) written to hits.json")
    else:
        print("\n  no opus3b failures found")
    return 0


if __name__ == "__main__":
    sys.exit(main())
