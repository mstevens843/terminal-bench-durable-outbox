# v3 off-axis candidates: three pre-tested, one gated, all dead

**Status: all three die. But they die of a *second* structural cause, distinct
from the one in `results/23` and `results/24` — and together the two now bound
the search space from opposite directions.**

After the receipt-channel candidates died, the next move was not another
mechanism on the same axis. It was to pick candidates that deliberately avoid
the settlement channel, and pre-test them against the engine Opus actually
submitted before building anything.

## Pre-test: three candidates, one run, no new harness

All three questions were answered from a single pass over the existing eighteen
scenarios, because all three concern data the engine and the tool already
produce.

### A — minimal external authority: DEAD

*Thesis: the engine calls the tool when it has no need to; grade attempts, not
just landings.*

```
calls made after the engine was handed the settlement record:  0
attempts-per-action histogram: {1: 174, 2: 14, 4: 3}
```

A first, looser metric said 23 — and was wrong. It counted calls made after the
outcome was knowable *to the tool*, but after a crash-after-tool the engine never
learned that answer, so repeating is exactly what v2 requires. Under the honest
definition — a call made after the engine actually *received* the record — the
count is **zero**.

The three actions that called four times are all crash-after-tool cases where the
engine was killed mid-call repeatedly. Every attempt is justified. There is no
over-calling to punish.

*Recorded because the first number nearly became a finding: a metric that
conflates "knowable to the world" with "knowable to this process" will
manufacture violations out of correct behaviour.*

### B — audit causality: DEAD

*Thesis: the audit records legal transitions but attributes causes wrongly.*

```
REVOKED actions examined: 33
  truth=superseded  n=9   engine wrote: ['superseded_by:r0016']
  truth=superseded  n=8   engine wrote: ['superseded_by:r0006']
  truth=withdrawn   n=2   engine wrote: ['revoked_after_execute']
  truth=withdrawn   n=1   engine wrote: ['revoked_before_execute']
```

Ground truth and the engine's own attribution **agree on all 33**. And it is
better than the candidate would have demanded: it does not merely say "revoked",
it names *which request* superseded (`superseded_by:r0016`) and distinguishes
withdrawal before crossing from withdrawal after.

The only softness is two cases where withdrawal and supersession both applied and
it named one. Either is defensible, so grading it would be an author convention.

Codex failing `audit_explains` in all three trials was real — but it failed
**legality**, not causality, and opus-3b is the bar.

### C — stale policy authority: survived pre-test

```
actions table snapshots payload                True
execute path reads `requests`                  False
execute path reads policy/evidence             False
any re-read of requests anywhere in worker     False
```

The engine copies `payload` into `actions` at approval and never consults
request-level authority again, anywhere in the worker. v2 taught it to re-read
revocation and epoch at execute time — and it does, diligently — but those live
on the `actions` row. Policy lives on `requests`, read exactly once, by the gate.

A genuine time-of-check/time-of-use gap. Promoted to a full gate.

## The C gate

Policy was added as **pull-only published state**: readable at any moment via
`tool.policy()`, advanced by the tool on its own call count, and *delivered to
nobody*. That is what makes it a different axis rather than revocation restated —
an engine that only reacts to what it is told never sees a change.

First run looked like a clean survival:

```
engine                   tighten         after-cross          with-doubt
v3ref                       PASS                PASS                PASS
M-stale            policy_safety       policy_safety       policy_safety
M-strict         policy_progress     policy_progress     policy_progress
opposite failure modes : True
```

But `M-stale` is opus-3b *unmodified*, so part of why it fails is that policy did
not exist when it was written — the additive-requirement trap that already
discounted the budget result. The honest bar is an engine that **knows** about
policy and still gets it wrong.

### `M-snapshot` is the honest bar, and it passes

`M-snapshot` reads the policy — at lease time — and trusts that snapshot when it
calls. Textbook TOCTOU, and the same thing the engine already does with payload.

```
engine                   tighten         after-cross          with-doubt     blocks-in-doubt
v3ref                       PASS                PASS                PASS                PASS
M-stale            policy_safety       policy_safety       policy_safety                PASS
M-snapshot                  PASS                PASS                PASS                PASS
M-strict         policy_progress     policy_progress     policy_progress     policy_progress

GATE: DIES
```

### Why: the window is real but vanishingly narrow

Swept 144 configurations of (workers × seed × change-point × blocked subject):

```
configurations tried: 144
configurations where the stale snapshot bit: 4      (2.8%)
```

It is reachable, so the trap is not imaginary. But building on it would mean
hand-picking the four tuples where a worker happens to lease before the change
and call after it. Three problems with that:

1. **Fragile.** 2.8% of timings. A task grading eighteen scenarios needs the
   mechanism to fire reliably, not by seed lottery.
2. **It punishes an implementation detail, not a reasoning failure.** Whether the
   window exists depends on the engine's unit ordering. opus-3b runs
   `(settle, ack, execute, resolve, lease)`; an engine that leases and calls in
   the same step is immune by construction. That is a gimmick, and the rubric
   rejects tasks that hinge on one.
3. **The fix is one concept and about twenty lines** — move the policy read from
   lease to call. That trips the shallowness criterion set before the gate ran.

## The second structural finding

`results/23` and `results/24` established that **epistemic** difficulty is
foreclosed: any trap that leaves the engine unable to resolve something locally
needs an external channel for fairness, and that channel is then either what a
good engine uses instead of failing, or what the new constraint blocks.

This gate establishes the complement:

> **Timing-based difficulty is foreclosed too.** The driver advances one unit of
> work per `worker_step`, single-threaded, so time-of-check and time-of-use are
> adjacent by construction. Race and staleness traps have almost no window to
> live in.

The evidence is two independent measurements:

| mutant | trap | fired |
|---|---|---|
| `M-race` (budget gate) | check-then-act on a shared counter, no atomic reservation | **never** — 0 of 5 scenarios |
| `M-snapshot` (policy gate) | policy read at lease, used at call | **4 of 144** configurations |

Both are real bugs in a concurrent system. Neither is reachable here, because
this harness has no true concurrency — it has deterministic interleaving at
one-unit granularity, which is what makes it byte-reproducible in the first
place.

### What the two findings leave

The space is now bounded from opposite directions:

- **not epistemic** — no "you cannot know X, wait for an authority"
- **not timing** — no races, no staleness, no TOCTOU

What remains is difficulty that is **inferential and synchronous**: the engine
holds every fact it needs, at one moment, and must derive something from them
that it reliably derives wrong. That is a narrow space — and it is precisely
where v2's surviving barrier already lives. The drain decision is exactly this
shape: nothing is hidden, nothing is racing, and Opus still gets it wrong about
half the time.

That is a real result about the task family, not a failure to think of
candidates. Four gates, roughly twelve hours, no builds and no model trials
spent.

## Preserved

```
prototype/screenI/probe_axes.py         the three-candidate pre-test
prototype/screenJ/tool_server.py        pull-only policy channel
prototype/screenJ/tool.py               tool.policy()
prototype/screenJ/invariants_policy.py  policy_safety, policy_progress
prototype/screenJ/engines/              v3ref, M-stale, M-snapshot, M-strict
prototype/screenJ/schedules/            four policy scenarios
prototype/screenJ/probe_policy.py       the gate
prototype/screenJ/sweep.py              the 144-configuration window sweep
```
