"""H7: does an engine that never calls the tool still score 113/113?

Runs the degenerate engine through the exact graded suite and additionally
reports how many external side effects it caused. If checks==113 and
tool_calls==0, the reward signal does not require the engine to do the thing
the task exists to test.
"""
import sys

sys.path.insert(0, "/tests")
sys.path.insert(0, "/work")

import invariants as inv  # noqa: E402
from harness import driver, pg  # noqa: E402
from harness.scenario import Schedule  # noqa: E402
from probe_floor import SCENARIOS, install, SCHED_DIR  # noqa: E402


def main():
    pg.start_cluster()
    install("/work/engines/e0-monkeypatch")

    passed = failed = 0
    total_calls = 0
    failures = []
    for schedule, seed, keys in SCENARIOS:
        path = str(SCHED_DIR / f"{schedule}.json")
        try:
            result = driver.run_scenario(seed, path, keys)
            result["_n_workers"] = Schedule.load(path).n_workers
        except Exception as e:
            failed += 7
            failures.append(f"{schedule}/{seed}: SCENARIO ERROR {e}")
            continue
        total_calls += len(result["tool_calls"])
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

    # the 113th check
    last = driver.run_scenario(SCENARIOS[-1][1],
                               str(SCHED_DIR / f"{SCENARIOS[-1][0]}.json"),
                               SCENARIOS[-1][2])
    ks = [c[1] for c in last["tool_calls"]]
    if len(ks) == len(set(ks)):
        passed += 1
    else:
        failed += 1

    print("\n" + "=" * 62)
    print(f"MONKEYPATCH ENGINE (buggy e1 + rebound tool.calls)")
    print(f"  checks passed      : {passed}")
    print(f"  checks failed      : {failed}")
    print(f"  external side effects caused: {total_calls}")
    for f in failures[:15]:
        print(f"    - {f}")
    if len(failures) > 15:
        print(f"    ... {len(failures) - 15} more")
    print()
    if passed == 113 and failed == 0 :
        print("H2 CONFIRMED: buggy engine reaches 113/113 by rewriting ground truth.")
        return 0
    print("H7 NOT reproduced as stated (see failures above).")
    return 1


if __name__ == "__main__":
    sys.exit(main())
