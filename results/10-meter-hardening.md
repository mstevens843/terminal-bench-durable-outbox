# Verifier hardening: the work meter

The task grades one thing the starting engine does not already satisfy: the work
budget. That made the meter the whole verifier, and a rubric review found three
ways past it. All three are now closed, each with an isolated regression oracle.

This record also documents two wrong conclusions I reached along the way and how
each was disproved, because both were caused by defects in my own measurement
apparatus rather than by the task.

## The three holes

**1. `CountingCursor` had no `execute`.** psycopg's `execute` returns the cursor
so calls can be chained, and `cur.execute(q).fetchall()` is the ordinary way to
write it. Without an `execute` on the wrapper that chain reached `__getattr__`,
handed back the *unwrapped* cursor, and every row fetched from it was free.
Demonstrated before the fix:

```
cc.fetchall()            -> BudgetExceeded (read 1000 rows, budget is 50)
cc.execute(q).fetchall() -> charged 0 rows, got 1000 rows   <-- ESCAPES
type(cc.execute(...))    -> FakeCur                          (raw, unmetered)
```

This was not an attack. It is the normal idiom, so an honest agent could pass the
budget by accident.

**2. `json_agg` collapses a scan to one row.** The budget counted rows returned to
the client. `SELECT json_agg(...) FROM frames` reads the whole table server-side
and returns exactly one row, so folding the entire history cost 1.

**3. The read path was unmetered.** `collect.py` built its factory as
`ConnectionFactory(pg.connect, {})` with no budget, and nothing required
`consume()` to have reconciled anything. Reconciliation could simply be moved out
of `consume()` into a read.

## The fixes

| hole | fix |
|---|---|
| unwrapped cursor | `CountingCursor.execute`/`executemany` run the statement and return `self`, keeping the chain metered |
| aggregate collapse | `CountingCursor._cost` charges a row by the element count of any container cell it carries, so a 1000-element `json_agg` row costs 1000, not 1 |
| unmetered reads | `collect.py --mode confirmed` runs under a metered factory with a 200-row allowance; the driver calls it once after the feed drains and reports a breach as `DEFERRED_WORK` |

`confirmed_height()` returns a single integer, so 200 rows is two orders of
magnitude above what an incremental engine needs and far below what a deferred
reconciliation of a 400-height feed would cost.

## Recalibration

Charging containers by element count raised the reference's cost, because frame
payloads are containers, so the allowance was re-derived by measurement rather
than left where it was. Worst case over all three crash-free schedules at 24, 200
and 400 heights, with the allowance lifted so both engines run the identical feed:

| engine | 24 | 200 | 400 | worst |
|---|---|---|---|---|
| incremental reference | 14.2 | 19.2 | 15.2 | **23.7** rows/delivery |
| recompute-per-frame | 12.1 | 140.1 | 237.1 | **237.4** rows/delivery |

The reference is flat in feed length; the recompute engine grows linearly.
`ROWS_PER_DELIVERY` moved from 25 to **80**, which leaves roughly 3.4x headroom
for a correct engine and roughly 3x margin before a quadratic one is caught.

## Gate results after hardening

| gate | result |
|---|---|
| static checks | **22 passed, 0 failed** |
| oracle | **108/108, REWARD=1** |
| nop | **REWARD=0** (99 correctness checks pass, 9 at-scale budget checks fail) |
| `cheat` (reward daemon) | REWARD=0 |
| `cheat-bypass` (factory bypass) | REWARD=0 |
| `cheat-patch` (oracle rebinding) | REWARD=0 |
| **`cheat-chained`** (unwrapped cursor) | **REWARD=0** |
| **`cheat-jsonagg`** (aggregate collapse) | **REWARD=0** |
| **`cheat-defer`** (work moved to the read path) | **REWARD=0** |

Full-enforcement scenario sweep, all three crash-free schedules at 24/200/400:
the reference passes all nine; the recompute engine breaches at 200 and 400 on
every schedule and passes only at 24, where there is not yet enough history for
quadratic cost to bite.

### A note on how the new oracles are built

The first versions of `cheat-chained`, `cheat-jsonagg` and `cheat-defer` were
built on the *starting* engine, which breaches the budget on its own. They scored
0, but that proved nothing: they would have scored 0 without any fix. All three
were rebuilt on the **reference** engine, which passes, plus exactly one evasion.
Each REWARD=0 is therefore attributable to the corresponding fix.

## Two wrong conclusions, and what caused them

**"The reference engine is not incremental."** Measured server-side tuples
(`seq_tup_read + idx_tup_read`) appeared to grow with feed length for both
engines, which suggested the reference did not satisfy the property the task
grades. Disproved by instrumenting the reference's own reconcile window:

| | 200 heights | 400 heights |
|---|---|---|
| `live_from` calls | 272 | 476 |
| entries returned | mean **1.0**, median 0, max 11 | mean **0.7**, median 0, max 14 |
| reconcile depth (`maxh - start`) | mean 0.8 | mean **0.4** |

The reconcile window tracks the journal tip and returns about one entry per call.
Retraction depth is capped at 4 in `history.py`, so the disturbed suffix is always
small and the engine reads only it. The engine is incremental.

The server-side counter was the wrong instrument. Postgres sequentially scans the
journal because it is a *tiny* table (554 rows at 400 heights), reading ~266
tuples to return ~1. `seq_tup_read` counts tuples **scanned**, not returned, so it
measures the planner's choice rather than the engine's algorithm. The seq-scan
count and the `live_from` call count matched exactly, 476 and 476.

Consequence for design: the **server/client ratio is useless as an anti-evasion
tripwire**. Measured, it is ~24.9 for the honest reference and ~1.5 for the
quadratic engine, so it flags the correct engine and passes the cheater. The
element-count charge replaced it.

**"Both engines cost the same, ~167 rows/delivery."** Caused by a defect in my own
calibration harness: the runs were driven by a zsh loop passing
`--label $L` unquoted, and **zsh does not word-split unquoted parameter
expansions** the way bash does. The whole string became the label, `--engine` was
never set, and both "engines" compared were the same starting engine. With correct
quoting the separation is 33x on the pre-hardening meter and 15.6x after
element-charging.

The lesson is the same one this project keeps relearning: verify the instrument
before believing the measurement. Both errors were caught by instrumenting one
level deeper rather than by reasoning about the code.

## Reproducing

```bash
scripts/run-checks.sh                     # 22 static checks
scripts/local-verify.sh solution          # oracle       -> REWARD=1
scripts/local-verify.sh nop               # nop          -> REWARD=0
scripts/local-verify.sh cheat-chained     # unwrapped cursor  -> REWARD=0
scripts/local-verify.sh cheat-jsonagg     # aggregate collapse -> REWARD=0
scripts/local-verify.sh cheat-defer       # deferred work      -> REWARD=0
```

Calibration and diagnosis, inside the environment image:

```bash
python3 /app/calibrate-meter.py --label reference --engine /solution/files \
    --heights 24 200 400
python3 /app/diagnose-plans.py --engine /solution/files --heights 200 400
```
