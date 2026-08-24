"""v3 candidate gate: does the Opus-3b solving engine already violate a
production-real ordering obligation that nothing currently grades?

CANDIDATE 2 -- per-subject external ordering.

A subject key can carry several actions over time: a request is superseded by a
higher-seq request for the same key, and the replacement is what should reach
the outside world. The engine under test deliberately retries a superseded
action whose earlier call was never answered, on the reasoning that the call
"was already out of the door". That is right about exactly-once per action and
silent about the subject: it permits the OLD intent to cross after the NEW one
already crossed.

In production that is replacing an order and then having the replaced one
execute afterwards. It is the failure that costs money.

This needs no change to the tool. The tool already stamps every call with its
own tick, and the request sequence gives each action its seq. Run it against the
existing eighteen scenarios and see whether the violation is already there.
"""
import shutil
import sys
from pathlib import Path

sys.path[:] = [p for p in sys.path if p not in ("/work", "")]
sys.path.insert(0, "/tests")
sys.path.insert(0, "/app")
sys.path.append("/work")

import invariants as inv  # noqa: E402
from harness import driver, pg, tool  # noqa: E402
from harness.scenario import Schedule  # noqa: E402

ENGINE_DIR = Path("/app/engine")
SCHED = Path("/app/harness/schedules")
HIDDEN = Path("/tests/schedules")

SCENARIOS = [
    ("serial-clean", 1009, 12), ("serial-clean", 1013, 16),
    ("two-workers", 1009, 12), ("two-workers", 1021, 16),
    ("revoke-while-leased", 1009, 12), ("revoke-while-leased", 1031, 16),
    ("crash-after-tool", 1009, 12), ("crash-after-tool", 1013, 16),
    ("crash-after-tool", 1031, 20), ("crash-after-lease", 1009, 12),
    ("crash-after-lease", 1021, 16), ("stale-lease", 1009, 12),
    ("stale-lease", 1013, 16), ("hostile-mix", 1009, 12),
    ("hostile-mix", 1021, 16), ("hostile-mix", 1031, 20),
    ("unknown-then-revoke", 1009, 12), ("unknown-then-revoke-noop", 1009, 12),
]


def path_for(name):
    h = HIDDEN / f"{name}.json"
    return str(h if h.exists() else SCHED / f"{name}.json")


def install(src):
    for f in Path(src).glob("*.py"):
        if f.name in ("types.py", "__init__.py"):
            continue
        shutil.copy(f, ENGINE_DIR / f.name)
    for pyc in ENGINE_DIR.rglob("__pycache__"):
        shutil.rmtree(pyc, ignore_errors=True)
    for m in [m for m in sys.modules if m == "engine" or m.startswith("engine.")]:
        del sys.modules[m]


def run(name, seed, keys):
    import json
    p = path_for(name)
    sched = json.loads(Path(p).read_text())
    tool.arm_plan({"unknowns": sched.get("unknowns", []),
                   "revokes": [dict(r, key="k%03d" % int(r["key_index"]))
                               if "key_index" in r else dict(r)
                               for r in sched.get("revokes", [])],
                   "receipt_after_invokes": int(sched.get("receipt_after_invokes", 0))})
    res = driver.run_scenario(seed, p, keys, reset_tool=False)
    tool.seal()
    rec = tool.dump()
    res["tool_calls"] = [tuple(c) for c in rec["calls"]]
    res["call_ticks"] = {int(k): v for k, v in rec["call_ticks"].items()}
    res["_tool"] = rec
    res["_n_workers"] = Schedule.load(p).n_workers
    return res


def check_key_ordering(result):
    """No action may cross the wire after a higher-seq action on its key did."""
    seq_of = {r["req_id"]: (r["key"], r["seq"]) for r in result["requests"]}
    ticks = result["call_ticks"]
    crossed = {}                      # action_id -> tick of its first call
    for seq, _idem, aid, _payload in result["tool_calls"]:
        t = ticks.get(seq, ticks.get(str(seq)))
        if t is not None:
            crossed[aid] = min(crossed.get(aid, t), t)
    bad = []
    for aid, t in crossed.items():
        if aid not in seq_of:
            continue
        key, s = seq_of[aid]
        for other, t2 in crossed.items():
            if other == aid or other not in seq_of:
                continue
            k2, s2 = seq_of[other]
            if k2 == key and s2 > s and t2 < t:
                bad.append((key, f"{other}(seq{s2})@{t2}", f"{aid}(seq{s})@{t}"))
    return bad


def main():
    pg.start_cluster()
    tool.ensure_server()
    engine = sys.argv[1] if len(sys.argv) > 1 else "/work/engines/opus3b"
    install(engine)
    print(f"engine: {engine}\n")
    total = 0
    for name, seed, keys in SCENARIOS:
        try:
            res = run(name, seed, keys)
        except Exception as e:
            print(f"  {name}/{seed}: SCENARIO ERROR {str(e)[:70]}")
            continue
        bad = check_key_ordering(res)
        base = []
        for cname, fn in inv.SAFETY:
            try:
                fn(res)
            except Exception:
                base.append(cname)
        flag = f"  <-- {len(bad)} ordering violation(s)" if bad else ""
        print(f"  {name:26s}/{seed:<5} existing_fails={base or '[]'}{flag}")
        for b in bad[:2]:
            print(f"        key {b[0]}: newer {b[1]} crossed BEFORE older {b[2]}")
        total += len(bad)
    print(f"\nTOTAL per-subject ordering violations: {total}")
    print("GATE:", "CANDIDATE SURVIVES" if total else "no violation - candidate dead")
    return 0 if total else 1


if __name__ == "__main__":
    sys.exit(main())
