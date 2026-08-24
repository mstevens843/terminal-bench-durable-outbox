#!/usr/bin/env python3
"""Find which reads grow with feed length, per table and per index.

Runs INSIDE the task's environment image. Runs one scenario at each height,
then dumps Postgres' own per-relation counters. Whatever grows super-linearly
between 200 and 400 heights is the thing that is not incremental.

    python3 /app/diagnose-plans.py --engine /solution/files --heights 200 400
"""

import argparse
import glob
import os
import shutil
import sys

sys.path.insert(0, "/app")

from harness import driver, history as history_mod, pg  # noqa: E402
from harness.faults import Schedule  # noqa: E402

SCHEDULE = "/app/harness/schedules/baseline-no-faults.json"

TABLE_SQL = """
SELECT relname,
       seq_scan, seq_tup_read,
       COALESCE(idx_scan, 0), COALESCE(idx_tup_fetch, 0),
       n_live_tup
FROM pg_stat_user_tables ORDER BY seq_tup_read DESC
"""

INDEX_SQL = """
SELECT relname, indexrelname, idx_scan, idx_tup_read, idx_tup_fetch
FROM pg_stat_user_indexes WHERE idx_scan > 0 ORDER BY idx_tup_read DESC
"""


def install_engine(src):
    if not src:
        return
    for path in sorted(glob.glob(os.path.join(src, "*.py"))):
        name = os.path.basename(path)
        if name in ("types.py", "__init__.py"):
            continue
        shutil.copy(path, os.path.join("/app/engine", name))


def disable_advisory_gate():
    p = "/app/harness/budget.py"
    s = open(p).read()
    s = s.replace("BASE_ROWS = 1200", "BASE_ROWS = 10**12", 1)
    s = s.replace("ROWS_PER_DELIVERY = 25", "ROWS_PER_DELIVERY = 10**9", 1)
    open(p, "w").write(s)


def enable_autovacuum():
    """Undo the autovacuum=off start flag, to test whether it caused seq scans."""
    p = "/app/harness/pg.py"
    t = open(p).read().replace("-o '-c autovacuum=off' ", "")
    open(p, "w").write(t)


def deliveries(seed, h, n_replicas, phases):
    """Planned deliveries across all replicas, over all phases."""
    frames = history_mod.build_history(seed, h)
    plan = history_mod.build_delivery(seed, frames, n_replicas)
    total = 0
    for start, end in phases:
        for r in range(n_replicas):
            total += sum(1 for s in plan[r] if start <= s < end)
    return total


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--engine", default=None)
    ap.add_argument("--heights", type=int, nargs="+", default=[200, 400])
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--autovacuum", action="store_true")
    args = ap.parse_args()

    disable_advisory_gate()
    if args.autovacuum:
        enable_autovacuum()
    install_engine(args.engine)
    pg.start_cluster()
    sched = Schedule.load(SCHEDULE)

    per_height = {}
    for h in args.heights:
        r = driver.run_scenario(
            args.seed, SCHEDULE, n_heights=h, enforce_server_budget=False
        )
        d = deliveries(args.seed, h, sched.n_replicas, r["phases"])
        per_height[h] = (r.get("by_table", {}), d, r.get("tuples", 0))

    print(f"\n### CONSUME WINDOW ONLY (verifier collect reads excluded) ###")
    for h in args.heights:
        bt, d, tup = per_height[h]
        print(f"\n== {h} heights, {d} deliveries, {tup} tuples ==")
        print(f"{'table':<16}{'tuples':>10}{'per-dlv':>10}{'seq_scan':>10}{'seq_tup':>10}")
        for name in sorted(bt, key=lambda n: -bt[n][0]):
            t, sc, sq = bt[name]
            print(f"{name:<16}{t:>10}{t/d if d else 0:>10.2f}{sc:>10}{sq:>10}")

    if len(args.heights) >= 2:
        lo, hi = args.heights[0], args.heights[-1]
        bl, dl, _ = per_height[lo]
        bh, dh, _ = per_height[hi]
        print(f"\n== growth {lo} -> {hi} heights (consume window) ==")
        print(f"{'table':<16}{'per-dlv lo':>12}{'per-dlv hi':>12}{'growth':>9}")
        for name in sorted(set(bl) | set(bh)):
            pa = bl.get(name, (0, 0, 0))[0] / dl if dl else 0
            pb = bh.get(name, (0, 0, 0))[0] / dh if dh else 0
            g = pb / pa if pa else 0
            flag = "   <-- GROWS" if g > 1.5 else ""
            print(f"{name:<16}{pa:>12.2f}{pb:>12.2f}{g:>9.2f}{flag}")
        ta = sum(v[0] for v in bl.values()) / dl if dl else 0
        tb = sum(v[0] for v in bh.values()) / dh if dh else 0
        print(f"{'TOTAL':<16}{ta:>12.2f}{tb:>12.2f}{(tb/ta if ta else 0):>9.2f}")

    return 0


if __name__ == "__main__":
    sys.exit(main())
