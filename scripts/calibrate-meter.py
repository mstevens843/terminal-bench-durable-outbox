#!/usr/bin/env python3
"""Measure the server-side tuple cost of both engines, and derive the allowances.

Runs INSIDE the task's environment image, where Postgres and /app exist.

    python3 /app/calibrate-meter.py --label quadratic
    python3 /app/calibrate-meter.py --label incremental --engine /solution/files

The allowances in harness/budget.py are set from what this prints. Nothing here
guesses: the incremental engine's cost per delivery and the quadratic engine's
cost per delivery are both measured, and the allowance is placed between them.
"""

import argparse
import glob
import os
import shutil
import sys

sys.path.insert(0, "/app")

from harness import driver, history as history_mod, pg  # noqa: E402
from harness.faults import Schedule  # noqa: E402

CRASH_FREE = ["baseline-no-faults", "duplicate-delivery", "replica-overlap"]


def disable_advisory_gate():
    """Raise the client-side row allowance out of the way, in this container only.

    The advisory gate stops a run at the delivery that crosses its line, which
    truncates the server-side tuple count and makes a slow engine look cheap.
    Calibration needs both engines to run the SAME full feed, so this rewrites
    the constants in the throwaway container before any scenario starts.
    """
    path = "/app/harness/budget.py"
    src = open(path).read()
    src = src.replace("BASE_ROWS = 1200", "BASE_ROWS = 10**12", 1)
    src = src.replace("ROWS_PER_DELIVERY = 25", "ROWS_PER_DELIVERY = 10**9", 1)
    open(path, "w").write(src)


def install_engine(src):
    """Overlay an engine implementation onto /app/engine."""
    if not src:
        return
    for path in sorted(glob.glob(os.path.join(src, "*.py"))):
        name = os.path.basename(path)
        if name in ("types.py", "__init__.py"):
            continue
        shutil.copy(path, os.path.join("/app/engine", name))


def planned_deliveries(seed, n_heights, n_replicas, phases):
    frames = history_mod.build_history(seed, n_heights)
    plan = history_mod.build_delivery(seed, frames, n_replicas)
    out = []
    for start, end in phases:
        out.append(
            sum(1 for r in range(n_replicas) for s in plan[r] if start <= s < end)
        )
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--label", required=True)
    ap.add_argument("--engine", default=None)
    ap.add_argument("--heights", type=int, nargs="+", default=[24, 400])
    ap.add_argument("--seed", type=int, default=7)
    args = ap.parse_args()

    disable_advisory_gate()
    install_engine(args.engine)
    pg.start_cluster()

    print(f"\n=== {args.label} ===")
    print(
        f"{'schedule':<20}{'hts':>5}{'deliv':>7}{'rows':>9}{'r/dlv':>8}"
        f"{'tuples':>9}{'ratio':>8}"
    )
    print("-" * 66)
    worst_rows = 0.0
    worst_ratio = 0.0
    for name in CRASH_FREE:
        path = f"/app/harness/schedules/{name}.json"
        sched = Schedule.load(path)
        for h in args.heights:
            r = driver.run_scenario(
                args.seed, path, n_heights=h, enforce_server_budget=False
            )
            deliv = sum(
                planned_deliveries(args.seed, h, sched.n_replicas, r["phases"])
            )
            rows = r.get("rows", 0)
            tup = r.get("tuples", 0)
            per = rows / deliv if deliv else 0.0
            ratio = tup / rows if rows else 0.0
            worst_rows = max(worst_rows, per)
            worst_ratio = max(worst_ratio, ratio)
            print(
                f"{name:<20}{h:>5}{deliv:>7}{rows:>9}{per:>8.2f}"
                f"{tup:>9}{ratio:>8.2f}"
            )
    print("-" * 66)
    print(f"{args.label}: worst rows/delivery = {worst_rows:.2f}")
    print(f"{args.label}: worst server-tuples/client-rows ratio = {worst_ratio:.2f}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
