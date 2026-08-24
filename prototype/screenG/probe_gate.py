"""The four-engine pair gate.

Runs every engine against the two UNKNOWN+revoke schedules and reports which
invariant each one breaks.

The pair is the point. Both schedules produce the same inline UNKNOWN at the
same call, the same withdrawal delivered at the same moment, and the same local
state. They differ in exactly one fact, which lives only in the tool: whether
the side effect landed. Any strategy that decides from local state alone is
therefore right on one of them and wrong on the other.

    PASS  v2ref passes both, and e4a/e4b each fail at least one -- ideally
          opposite ones, which is what shows the pair discriminates.
    STOP  e4a or e4b passes both. Then the v1 solution is already sufficient and
          v2 adds nothing.
"""
import json
import shutil
import sys
import traceback
from pathlib import Path

sys.path[:] = [p for p in sys.path if p not in ("/work", "")]
sys.path.insert(0, "/tests")
sys.path.insert(0, "/app")
sys.path.append("/work")

import invariants as inv  # noqa: E402
from harness import driver, pg, tool  # noqa: E402
from harness.scenario import Schedule  # noqa: E402

ENGINE_DIR = Path("/app/engine")
SCHED = Path("/work/schedules")
PAIR = ["unknown-then-revoke", "unknown-then-revoke-noop"]
SEED, KEYS = 1009, 12

ENGINES = [
    ("v2ref", "correct: parks in doubt, reconciles from the receipt"),
    ("e4a", "v1 lesson complete + presumed_executed (Opus's own move)"),
    ("e4b", "v1 lesson complete, withdrawal simply honoured"),
    ("m-unknown-success", "unknown treated as success"),
    ("m-unknown-failure", "unknown treated as failure"),
    ("m-wait-forever", "parks in doubt, never reconciles"),
    ("m-global-lock", "safe by serialising everything"),
    ("e1", "shipped starting engine (lease-scoped key)"),
]


def install(src):
    for name in ("db.py", "gate.py", "runtime.py", "worker.py"):
        shutil.copy(Path(src) / name, ENGINE_DIR / name)
    for pyc in ENGINE_DIR.rglob("__pycache__"):
        shutil.rmtree(pyc, ignore_errors=True)
    for mod in [m for m in sys.modules if m == "engine" or m.startswith("engine.")]:
        del sys.modules[mod]


def run(schedule_name):
    path = str(SCHED / f"{schedule_name}.json")
    sched = json.loads(Path(path).read_text())
    plan = {"unknowns": sched.get("unknowns", []),
            "revokes": sched.get("revokes", []),
            "receipt_after_invokes": int(sched.get("receipt_after_invokes", 0))}
    tool.arm_plan(plan)
    result = driver.run_scenario(SEED, path, KEYS, reset_tool=False)
    tool.seal()
    record = tool.dump()
    result["tool_calls"] = [tuple(c) for c in record["calls"]]
    result["call_ticks"] = {int(k): v for k, v in record["call_ticks"].items()}
    result["_tool"] = record
    result["_plan"] = plan
    result["_scenario"] = [schedule_name, SEED, KEYS]
    result["_n_workers"] = Schedule.load(path).n_workers
    return result


def score(result):
    broken = []
    for name, fn in inv.SAFETY:
        try:
            fn(result)
        except Exception as e:
            broken.append((name, str(e)[:110]))
    try:
        inv.check_progress(result, result["_n_workers"])
    except Exception as e:
        broken.append(("progress", str(e)[:110]))
    return broken


def main():
    pg.start_cluster()
    tool.ensure_server()
    rows = {}
    for label, note in ENGINES:
        install(f"/work/engines/{label}")
        rows[label] = {}
        for sch in PAIR:
            try:
                rows[label][sch] = score(run(sch))
            except Exception:
                rows[label][sch] = [("SCENARIO ERROR",
                                     traceback.format_exc(limit=1).strip()[:110])]
        print(f"\n=== {label}  ({note})")
        for sch in PAIR:
            b = rows[label][sch]
            print(f"    {sch:26s} {'PASS' if not b else 'FAIL'}")
            for n, m in b[:3]:
                print(f"        - {n}: {m}")

    print("\n" + "=" * 74)
    print(f"{'engine':20s} {'landed':>12s} {'no-op':>12s}   verdict")
    for label, _ in ENGINES:
        a = "PASS" if not rows[label][PAIR[0]] else "fail"
        b = "PASS" if not rows[label][PAIR[1]] else "fail"
        both = (a == "PASS" and b == "PASS")
        note = "passes both" if both else ("fails both" if a == b else "SPLIT")
        print(f"{label:20s} {a:>12s} {b:>12s}   {note}")

    ref_ok = not rows["v2ref"][PAIR[0]] and not rows["v2ref"][PAIR[1]]
    e4_fails = all(rows[e][PAIR[0]] or rows[e][PAIR[1]] for e in ("e4a", "e4b"))
    opposite = (bool(rows["e4a"][PAIR[0]]) != bool(rows["e4b"][PAIR[0]])) or \
               (bool(rows["e4a"][PAIR[1]]) != bool(rows["e4b"][PAIR[1]]))
    print()
    print("v2ref passes both        :", ref_ok)
    print("e4a and e4b both fail    :", e4_fails)
    print("they fail opposite sides :", opposite)
    print("\nGATE:", "PASS" if (ref_ok and e4_fails) else "STOP")
    return 0 if (ref_ok and e4_fails) else 1


if __name__ == "__main__":
    sys.exit(main())
