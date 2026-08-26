# v3 candidate gate: aggregate subject budget

**Status: DIES. Third candidate killed at the gate, and the third to die of the
same root cause — which is now the finding.**

Gated on the same bar as the others: a candidate survives only if it breaks the
engine Claude Opus actually submitted when it solved v2, while a correct
reference still passes, and only if a plausible-but-wrong pair fails on
*opposite* checks.

## The candidate

A subject carries an execution cap. Every action that reaches the tool consumes
one unit. **The tool does not enforce it** — it records calls and knows nothing
about budgets, exactly as a payment rail knows nothing about your spending
limit. Honouring the cap is the engine's job.

The intended squeeze, and it is a real one:

| situation | wrong move | consequence |
|---|---|---|
| action in doubt holds a reservation | release it early | if the call landed, the next action overspends the cap |
| same | hold it forever | approved work that fits the cap never runs |
| two workers, one unit left | check-then-act | both spend the last unit |

Only the settlement record tells reservation from spend. `BUDGET = 3` in
`limits.py`, so the cap binds in every scenario.

## What worked

The required pair **split correctly** on the four scenarios that ran:

```
engine                  contention        in-doubt  unknown-landed           crash
v3ref                         PASS            PASS            PASS            PASS
M-release-early               PASS   budget_safety   budget_safety            PASS
M-hold-forever                PASS  budget_progress           PASS            PASS
opus3b               budget_safety   budget_safety   budget_safety   budget_safety
```

`M-release-early` breaks the cap; `M-hold-forever` leaves affordable work undone.
Opposite checks, as required. So the squeeze is genuine **when the settlement
channel is reachable**.

## Why it dies

### 1. The hatch is unreachable, and that is structural

`budget-revoke` errors for **every** budget engine, including the correct
reference. Diagnosed directly:

```
BUDGET=3   invokes=3   ledger=2
receipts created=3
  idem::r0001  LANDED      ready_after=4  delivered=None
  idem::r0004  NOT_LANDED  ready_after=5  delivered=None
  idem::r0009  LANDED      ready_after=6  delivered=None
```

Settlement records become visible after N *further calls*. The budget caps calls
at 3. Every record needs 4, 5 or 6. **None is ever delivered, nothing settles,
and the scenario livelocks — for a correct engine.** That is unfair, not hard.

It is not tunable, because the two requirements are in direct opposition:

- The v2 pair requires that receipt visibility **cannot be advanced by the
  engine** — otherwise an engine resolves its own doubt on demand and the pair
  stops discriminating. That is why receipt timing is tied to the tool's own
  call count and why the public heartbeat was removed.
- The budget cap requires that receipt visibility **advance without further
  calls** — because the cap is precisely a limit on calls.

Any engine-drivable signal can be fast-forwarded; any call-driven signal is
blocked by the cap. There is no clock left that satisfies both.

### 2. The concurrency barrier does not exist

`M-race` — which checks remaining budget and then acts, without an atomic
reservation — **passes everything**. The driver advances one worker at a time by
construction, so there is no true concurrency and an atomic conditional UPDATE is
indistinguishable from a read-then-write. The sub-barrier I expected to carry
half the difficulty cannot be exercised at all in this harness.

### 3. What remains is not an independent barrier

Strip the deadlock and the concurrency angle, and the surviving decision is:
*hold the reservation until the record says otherwise, then release.* That is the
**same** decision as v2's drain — trust the settlement, do not guess — applied to
a counter instead of a state field.

An engine that gets the v2 drain right almost certainly gets this right, so the
two probabilities are correlated rather than independent. Since the whole reason
to add a barrier was to multiply `p`, a correlated barrier buys close to nothing.

### 4. `opus3b` fails only because the feature is absent

It breaks `budget_safety` on all five scenarios — but only because it has no
budget machinery at all, having never been asked for any. That is the
"additive requirement" failure mode flagged before the gate ran, and it is not
evidence of difficulty.

### 5. Semantics growth

Making it run at all required exempting `completion` (an action the cap makes
unaffordable is not "stuck"), teaching the engine not to lease what it cannot
fund, and implying a new terminal state for unaffordable work. That is surface
area, and the rubric rejects difficulty-by-corner-case.

## The finding, which is the point

Three candidates, three deaths, one cause:

| candidate | how it died |
|---|---|
| per-subject ordering | the engine already handled it — zero violations |
| bounded idempotency window | fairness needs a reconciliation path; **a good engine uses that path instead of falling into the trap** |
| aggregate budget | fairness needs a reconciliation path; **the constraint makes that path unreachable** |

> In this task family, difficulty and fairness are coupled through the same
> channel. Every trap severe enough to break a good engine leaves an action it
> cannot resolve locally, so fairness demands an external settlement channel —
> and that channel is then either the thing a good engine uses instead of
> failing, or the thing the new constraint blocks.

This is the identifiability vise from `FINDINGS.md` specialised to durable
workflows. There the answer was computable from shipped data; here the escape
hatch required for solvability is the same one that removes the difficulty.

v2 escapes it only because its hatch is reachable *and* unfast-forwardable at the
same time — the receipt arrives on the tool's schedule, and the engine can
neither hurry it nor avoid needing it. That balance is narrow, and two attempts
to add a second barrier alongside it both broke it.

## Verdict

**Dead.** Roughly three hours, no build, no model trials.

Kill criteria hit:
- *"If a correct reference cannot pass, kill as unfair."* — `budget-revoke`
  deadlocks the reference.
- *"If the only reason Opus 3b fails is 'budget feature absent', kill or
  downgrade."* — that is the only reason.
- *"If the fairness escape hatch defuses the trap like bounded-window did,
  kill."* — worse: the constraint makes the hatch unreachable.

Not one barrier and not two: the same barrier restated on a different field.

## Preserved

```
prototype/screenI/limits.py             BUDGET = 3
prototype/screenI/invariants_budget.py  budget_safety, budget_progress
prototype/screenI/schedules/            five budget scenarios
prototype/screenI/engines/              v3ref, M-release-early, M-hold-forever,
                                        M-race, opus3b
prototype/screenI/probe_budget.py       the gate
```
