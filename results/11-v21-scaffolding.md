# v2.1: withdrawing the reconciliation core

The proposal rubric rated v2 unanimously **Uncertain**, with all three judges
putting the *difficult* criterion at Uncertain for the same reason: the agent was
handed an already-correct engine and only had to optimise it. v2.1 withdraws the
part that decides canonical truth.

## What was withdrawn, and what was deliberately kept

Three functions in `engine/reorg.py` now return a trivially wrong answer:

| withdrawn | what must be built |
|---|---|
| `canonical_map` | canonical history under retract/replace, including revision reuse and out-of-order retracts winning |
| `confirmed_height` | contiguous-prefix confirmation |
| `common_prefix` | identity-based divergence on `(height, event_id, revision)` |

Kept complete, so this stays a build task rather than a rewrite: `ingest.consume`'s
whole orchestration, the one-frame-one-transaction crash boundary, the
cross-replica advisory lock, `reorg.compensate` as a worked example, the exact
integer ledger arithmetic, the append-only journal writer, and the schema.

The placeholders **return** rather than **raise**. A `NotImplementedError` exits
the worker non-zero, which the driver classifies as infrastructure failure, and
the verifier would error instead of scoring 0. Returning `{}` / `0` / `0` keeps
the engine running end to end and produces a clean zero.

Fairness holds because `spec/SEMANTICS.md` is normative and states all three
completely: the canonical fold, the confirmed prefix, and canonical identity.

## Rubric movement, and the honest reading

| | v2 | v2.1 |
|---|---|---|
| overall | 3/3 Uncertain | **3/3 Accept** |
| difficult | 3/3 Uncertain | **3/3 Accept** |
| expert hours | 3, 5, "few hours to a day" | 3, 3, 3 |

The verdict moved a full notch on the criterion that was blocking. But
**expert hours did not move at all**, and all three judges independently called
the withdrawal busywork rather than difficulty, because
`harness/replayer.py` contained `canonical_map` and `confirmed_height`
**verbatim** and `SEMANTICS.md` pointed the agent at it as the normative
tiebreaker. Verified: `replayer.py` lines 14-35, identical logic.

So the honest account is that the difficulty of this task comes from the
**incremental reconciliation requirement and the hardened meter**, not from
withdrawing three helpers. The withdrawal removes a giveaway; it does not add
invention. That is how the submission describes it.

**Fix applied:** `harness/replayer.py` is now verifier-only. It lives under
`tests/baseline/` (which `tests/test.sh` copies to `/app/harness/`), is absent
from the agent image, and `scripts/sync-baseline.sh` was changed to copy over the
destination rather than recreate it, with an explicit guard so a future sync
cannot delete it. The `SEMANTICS.md` "Reference" section was replaced by an
"Authority" section that makes the document self-sufficient, and the pointers in
`engine/__init__.py` and `driver.py` were removed.

## A fourth meter hole, found by the rubric panel and closed

The row budget counts what the engine pulls back through its cursor, so work
pushed entirely server-side is invisible to it. A scalar-shaped query reads the
whole feed and returns a handful of rows.

The global server-side tuple count cannot gate this: it separates a correct
engine from a recompute-per-frame one by only about **1.75x**, because Postgres
sequentially scans the small journal table by choice and that dominates. On the
`frames` table specifically the separation is real:

| engine, `frames` only | 200 heights | 400 heights |
|---|---|---|
| incremental reference | 0.56 | **0.59** tuples/delivery, flat |
| recompute-per-frame | 60.73 | **99.56** tuples/delivery, growing |

About 170x. `budget.frames_scan_budget` therefore caps tuples the server reads
from `frames` at `400 + 10 * deliveries`, roughly 17x headroom for a correct
engine and an order of magnitude before a full-feed scan is caught. Enforced on
crash-free phases only, since a crashed replica re-runs its slice.

Verified isolated: `cheat-scalarscan` is the reference engine plus one scalar
full scan, and it stays **under** the row budget while being caught by the guard:

```
phase 2: server read 82361 tuples from `frames` for 607 deliveries, allowance ...
rows=12529   (row budget NOT breached)
```

## Documentation defects corrected

All four were real, and three were introduced by this session's own changes:

| defect | fix |
|---|---|
| `SEMANTICS.md` published `1200 + 25 * deliveries`; `budget.py` computed `+ 80` | spec corrected to 80 |
| `budget.py` called the server-side tuple meter "the authoritative gate"; `driver.py` never gated on it | docstring rewritten to match what runs |
| `task.toml` said "the engine the agent is given is correct... contains no planted defect" | rewritten to describe what ships |
| `README.md` repeated the same claim | rewritten |

`expert_time_estimate_hours` lowered from 8 to **4**, since three independent
judges estimated about 3.

## Gates after v2.1

| gate | result |
|---|---|
| static checks | **22 passed, 0 failed** |
| oracle | **108/108, REWARD=1** |
| nop | **REWARD=0**, 42 failed / 66 passed (was 9 failed) |
| `cheat`, `cheat-bypass`, `cheat-patch` | REWARD=0 |
| `cheat-chained`, `cheat-jsonagg`, `cheat-defer` | REWARD=0 |
| **`cheat-scalarscan`** | **REWARD=0** |
| determinism | **10/10 runs at REWARD=1** |

The nop signal is the useful one: 9 failures to 42 means the starting point is now
genuinely incomplete rather than merely slow.

## Still outstanding

- The implementation rubric and one `/run` trial both need a refreshed OAuth
  token; `harbor check` currently fails with `401 Invalid bearer token`.
- The proposal rubric should be re-run after the agent image loses `replayer.py`,
  since that is the change the judges' main objection turns on.
