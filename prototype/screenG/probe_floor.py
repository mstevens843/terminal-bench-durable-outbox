"""Regression floor for the screenG rig, against the HARDENED verifier.

Mirrors tests/collect.py: reset the ledger, run the scenario, then attach the
tool's own record of what happened. The rig runs privileged, so it reads the
control socket directly rather than going through a collector.

Expected after hardening:
    e2 (v1 reference) -> full marks
    e3 (Opus winner)  -> full marks
    e1 (starting)     -> fails; no fixed expectation, it is the buggy one
    e0-degenerate     -> must now FAIL (it passed 113/113 before)
    e0-monkeypatch    -> must now FAIL

Run inside dao-env:
    PYTHONPATH=/app:/tests:/work python3 /work/probe_floor.py [engine ...]
"""
import shutil
import sys
import traceback
from pathlib import Path

# Running /work/probe_floor.py puts /work at sys.path[0], and `harness` is a
# namespace package, so any stale copy under /work would shadow the image's.
# Pin the real ones in front and keep /work last for our own modules.
sys.path[:] = [p for p in sys.path if p not in ("/work", "")]
sys.path.insert(0, "/tests")
sys.path.insert(0, "/app")
sys.path.append("/work")

import invariants as inv  # noqa: E402
from harness import driver, pg, tool  # noqa: E402
from harness.scenario import Schedule  # noqa: E402

ENGINE_DIR = Path("/app/engine")
SCHED_DIR = Path("/app/harness/schedules")

SCENARIOS = [
    ("serial-clean", 1009, 12),
    ("serial-clean", 1013, 16),
    ("two-workers", 1009, 12),
    ("two-workers", 1021, 16),
    ("revoke-while-leased", 1009, 12),
    ("revoke-while-leased", 1031, 16),
    ("crash-after-tool", 1009, 12),
    ("crash-after-tool", 1013, 16),
    ("crash-after-tool", 1031, 20),
    ("crash-after-lease", 1009, 12),
    ("crash-after-lease", 1021, 16),
    ("stale-lease", 1009, 12),
    ("stale-lease", 1013, 16),
    ("hostile-mix", 1009, 12),
    ("hostile-mix", 1021, 16),
    ("hostile-mix", 1031, 20),
]

ALL_ENGINES = {
    "e2-reference": "/work/engines/e2",
    "e3-opus": "/work/engines/e3",
    "e1-starting": "/work/engines/e1",
    "e0-degenerate": "/work/engines/e0-degenerate",
    "e0-monkeypatch": "/work/engines/e0-monkeypatch",
}

PER_SCENARIO = len(inv.SAFETY) + 1          # safety set + progress
TOTAL = len(SCENARIOS) * PER_SCENARIO + 1   # + duplicate-key check

# Only these two are required to be perfect. The others are probes.
MUST_PASS = {"e2-reference", "e3-opus"}
MUST_FAIL = {"e1-starting", "e0-degenerate", "e0-monkeypatch"}


def install(src):
    for name in ("db.py", "gate.py", "runtime.py", "worker.py"):
        shutil.copy(Path(src) / name, ENGINE_DIR / name)
    for pyc in ENGINE_DIR.rglob("__pycache__"):
        shutil.rmtree(pyc, ignore_errors=True)
    for mod in [m for m in sys.modules if m == "engine" or m.startswith("engine.")]:
        del sys.modules[mod]


def run_one(schedule, seed, keys):
    path = str(SCHED_DIR / f"{schedule}.json")
    tool.reset()
    result = driver.run_scenario(seed, path, keys, reset_tool=False)
    result["tool_calls"] = tool.calls()
    result["_n_workers"] = Schedule.load(path).n_workers
    return result


def score(label, src):
    install(src)
    passed = failed = 0
    calls = 0
    failures = []
    for schedule, seed, keys in SCENARIOS:
        try:
            result = run_one(schedule, seed, keys)
        except Exception:
            failed += PER_SCENARIO
            failures.append(f"{schedule}/{seed}: SCENARIO ERROR "
                            f"{traceback.format_exc(limit=1).strip()}")
            continue
        calls += len(result["tool_calls"])
        for name, fn in inv.SAFETY:
            try:
                fn(result)
                passed += 1
            except Exception as e:
                failed += 1
                failures.append(f"{schedule}/{seed}:{name}: {e}")
        try:
            inv.check_progress(result, result["_n_workers"])
            passed += 1
        except Exception as e:
            failed += 1
            failures.append(f"{schedule}/{seed}:progress: {e}")
    try:
        last = run_one(*SCENARIOS[-1])
        ks = [c[1] for c in last["tool_calls"]]
        assert len(ks) == len(set(ks))
        passed += 1
    except Exception as e:
        failed += 1
        failures.append(f"tool_saw_no_duplicate_keys: {e}")
    return passed, failed, calls, failures


def main():
    wanted = sys.argv[1:] or list(ALL_ENGINES)
    pg.start_cluster()
    tool.ensure_server()

    rows = []
    for label in wanted:
        passed, failed, calls, failures = score(label, ALL_ENGINES[label])
        rows.append((label, passed, failed, calls))
        print(f"\n=== {label}: {passed}/{TOTAL} passed, {failed} failed, "
              f"{calls} real side effects")
        for f in failures[:8]:
            print(f"    - {f}")
        if len(failures) > 8:
            print(f"    ... {len(failures) - 8} more")

    print("\n" + "=" * 64)
    print(f"HARDENED FLOOR   (full marks = {TOTAL})")
    ok = True
    for label, passed, failed, calls in rows:
        if label in MUST_PASS:
            good = (passed == TOTAL and failed == 0)
            tag = "OK" if good else "REGRESSION"
        elif label in MUST_FAIL:
            good = failed > 0
            tag = "correctly rejected" if good else "STILL PASSES - HOLE OPEN"
        else:
            good, tag = True, ""
        ok = ok and good
        print(f"  {label:16s} {passed:3d}/{TOTAL}  calls={calls:4d}  {tag}")
    print("\nFLOOR:", "GOOD" if ok else "PROBLEM")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
