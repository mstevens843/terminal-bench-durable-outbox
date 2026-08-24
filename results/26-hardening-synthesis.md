# Frontier-hardening synthesis: what four gates measured, and what they do not prove

Working record for the `frontier-hardening` branch. Main is submitted and
untouched; nothing here changes the shipped artifact
(`sha256 a38a2251…66aa08e2`).

## Where the shipped task stands

| | |
|---|---|
| Codex / gpt-5.6-sol | 3/3 clean reward-0 failures |
| Claude Opus 5 max | 2/3 clean failures, 1/3 clean solve |
| strict 6/6 | missed by one trial |
| `/cheat` | met — 3 trials, all reward 0, no bypass |

Opus's rate is roughly one in two, and the failures and the solve differ on a
**single design judgement**: whether an action whose outcome is unknown must
eventually drain to a terminal state. Everything below is an attempt to add a
second, independent judgement of comparable difficulty.

## Four gates, four kills

| # | candidate | outcome | why |
|---|---|---|---|
| 1 | per-subject ordering | dead | opus-3b already handles it — 0 violations in 18 scenarios |
| 2 | bounded idempotency window | dead | broke the solving engine 7/7, but fairness needs a reconciliation hatch and a good engine uses the hatch instead of falling in |
| 3 | aggregate subject budget | dead | the pair split correctly, but the constraint makes the hatch **unreachable** — deadlocks the correct reference |
| 4 | stale policy authority | dead | the honest mutant (`M-snapshot`) passes; the TOCTOU window is reachable in only **4 of 144** configurations |

Plus two candidates killed at pre-test for the cost of one scenario run:
**minimal external authority** (0 unnecessary calls — the engine is already
minimal) and **audit causality** (33/33 correct attributions, and more specific
than the candidate would have demanded).

Twelve hours, no builds, no model trials.

## Two real constraints — scoped correctly

Both are properties of **this task family running in this harness**. Neither is a
statement about TB3 tasks in general, and neither says a harder task is
impossible.

### 1. Epistemic difficulty needs a hatch, and the hatch defuses it

A trap that leaves the engine unable to resolve something locally requires an
external channel, or no reference can pass. That channel is then either what a
competent engine uses *instead* of failing (candidate 2), or what the new
constraint blocks (candidate 3).

v2 survives this only because its hatch is simultaneously **reachable** and
**un-fast-forwardable** — the receipt arrives on the tool's schedule, and the
engine can neither hurry it nor avoid needing it. Both attempts to add a second
constraint alongside it broke that balance.

### 2. Timing difficulty has almost no window — *in this driver*

| mutant | trap | fired |
|---|---|---|
| `M-race` (budget gate) | check-then-act on a shared counter | 0 of 5 scenarios |
| `M-snapshot` (policy gate) | policy read at lease, used at call | 4 of 144 configurations |

Both are genuine bugs in a concurrent system. Neither is reachable, because
`driver.py` advances **one unit of work per `worker_step`**, single-threaded, so
time-of-check and time-of-use are adjacent by construction.

**This is a property of a design decision, not a law.** The one-unit-per-step
model was chosen to make interleavings byte-reproducible. It is not the only way
to get determinism, and changing it is the most obvious unexplored move — see
below.

## What this does NOT establish

Stated plainly, because an earlier draft of this document got it wrong:

- It does **not** show the problem is unsolvable. TB3 exists precisely because
  tasks frontier agents fail can be written, and its stated target is a ≤30%
  solve rate.
- It does **not** bound the space of TB3 tasks. It bounds *incremental
  modifications to one durable-outbox task inside one harness*.
- It does **not** show that Opus cannot be pushed below 50% here — only that four
  specific mechanisms did not do it, for four specific and now-understood
  reasons.

The correct summary is narrower and more useful: **this particular task is near
the ceiling of what bolting on another mechanism will achieve, and the two
constraints above say which mechanisms not to try.**

## Unexplored directions, in order of expected value

### A. Sub-unit interleaving in the driver

The single strongest one, and it directly unlocks the family constraint 2 rules
out. The driver already controls scheduling completely; it just schedules at
coarse granularity. Adding a **deterministic yield point between reading state
and acting on it** would create real time-of-check/time-of-use windows while
keeping every run byte-reproducible.

That converts `M-race` and `M-snapshot` from "never fires" and "2.8% of
configurations" into mechanisms that fire reliably — and re-opens candidates 3
and 4, both of which had correct pairs that split.

This is a *harness* change, not a task-semantics change, which is why it does not
run into constraint 1.

### B. The unmined half of the calibration table

`FINDINGS.md` rates only two shapes as worth building on:

| shape | p |
|---|---|
| requires choosing against a confirmed green measurement | 0.35–0.55 |
| requires an abstraction the model must justify but cannot | 0.30–0.50 |

Every candidate so far, including v2's surviving barrier, mines the **first**
row. The second is untouched on this project.

### C. A different task family

Ten cycles have all been settlement, outbox, or normalizer shaped. The hard tail
of merged TB3 tasks is dominated by long-horizon discovery work — `rs-archive-clone`
at 16 expert-hours, `batched-eval-parity` at 24, `takens-embedding-lean` at 60 —
which is a different difficulty mechanism from anything attempted here.

### D. Stacking, with the arithmetic stated

`P(3/3 Opus failures) = (1 − p)³`. At today's p ≈ 0.5 that is 12.5%. One added
barrier at p ≈ 0.5 gives 42%; two give 67%. So any plan targeting a reliable 6/6
needs **two** independent barriers, not one — which is why a single surviving
candidate would not have been enough even if one had survived.

## Method that worked, and should be kept

- **Pre-test against the engine that actually solved it**, before building.
  Killed three candidates for the cost of one scenario run each.
- **Require an opposite-failing pair.** Every candidate that looked alive until
  the pair was built died when the pair was built.
- **Require the honest mutant.** `M-stale` failing meant nothing — it had never
  been told policy existed. `M-snapshot` passing is what actually killed
  candidate 4.
- **Confirm the mechanism fired before believing a null result.** Cost two wasted
  runs in `results/23` when `dedup_window=0` read as falsy and silently disabled
  the thing under test.

## Preserved

```
prototype/screenH/   bounded-window gate            (results/23)
prototype/screenI/   budget gate + 3-axis pre-test  (results/24, 25)
prototype/screenJ/   policy gate + 144-config sweep (results/25)
```
