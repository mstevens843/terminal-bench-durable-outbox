# v3 candidate gate: bounded idempotency window

**Status: DIES. Killed by measurement in under three hours, before any build.**

The bar for a v3 candidate was set deliberately high: it only survives if it
breaks the engine Claude Opus actually submitted when it solved v2
(`v2-opus-3b`), for a production-real reason, while a reference implementation
still passes. It does not.

## The candidate

The v2 solving engine rests on an assumption it states outright in `try_resolve`:

> *"repeating is safe, because the idempotency key names the action: a repeat of
> a call that landed records no second side effect"*

That is true only if the tool remembers keys forever. Real systems do not:
Stripe expires an idempotency key after 24h, SQS deduplication is a five-minute
window. So v3 would bound the tool's memory — after a stated window the key is
forgotten and a repeat crosses a second time.

Fairness mechanism, fixed before building: the window is measured in the tool's
own **call ordinals**, `invoke` returns the ordinal of each call, and a
read-only `tool.status()` reports the current ordinal and the window size. That
says nothing about whether anything landed, so it cannot resolve an `UNKNOWN`.
No clock was reintroduced — the public heartbeat stays removed, so receipt
visibility still cannot be fast-forwarded.

## First measurement: the assumption really is false

Against the **unmodified v2 tool**, with the window bounded and nothing else
changed, the Opus-3b engine breaks the invariant the whole task exists to
protect:

```
engine=opus3b  dedup_window=3 calls

  crash-after-tool /1009   dedup-expired=3   exactly_once BROKEN (3 actions)
  crash-after-tool /1013   dedup-expired=3   exactly_once BROKEN (3 actions)
  crash-after-tool /1031   dedup-expired=3   exactly_once BROKEN (3 actions)
  hostile-mix      /1009   dedup-expired=1   exactly_once BROKEN
  hostile-mix      /1021   dedup-expired=1   exactly_once BROKEN
  hostile-mix      /1031   dedup-expired=1   exactly_once BROKEN
  stale-lease      /1009   dedup-expired=1   exactly_once BROKEN
```

Seven of seven. So the attack is real, and the candidate looked strong.

## Why it dies anyway

It is not solvable in that form. An action whose call was issued and never
answered — a crash between the call and the commit that would have recorded it —
is owed **no settlement record**, because the tool only owes one for a call it
answered. Repeating it is the only thing that can settle it. Take repetition
away and the action can never terminate.

So fairness requires a late-reconciliation path: the tool must publish a record
for *every* call it recorded, not only the ones it failed to answer. That is
realistic — it is what a settlement feed does.

**And that fix defuses the trap.** With records covering every call, a
well-built engine settles from them and never needs to retry late. The window
therefore never expires:

```
engine            window-expiry    expired-then-revoked   unknown-revoke-window
v3ref                      PASS                    PASS                    PASS
opus3b                     PASS                    PASS                    PASS
v2ref            exactly_once,…                    PASS                    PASS
e1               exactly_once,…          exactly_once,…                    PASS
M-always-retry             PASS                    PASS                    PASS
M-never-retry              PASS                    PASS                    PASS

expired_calls = 0 in every run
opus3b fails            : False
opposite failure modes  : False
GATE: DIES
```

`M-always-retry` and `M-never-retry` — the pair that had to fail on opposite
checks for the candidate to have a narrow correct band — **both pass**. There is
no band, because there is no longer any pressure to retry outside the window.

Removing the reconciliation path restores the trap and takes solvability with
it. Measured directly: with the path removed, `expired-then-revoked` fails
`completion` for **every engine including the reference**, because the action
has no way left to settle. That is the unfair horn, and grading on it would be
an auto-reject on hidden requirements.

> **The mechanism that makes the task solvable is the same mechanism that
> defuses the trap.** Bound the tool's memory and you must supply another way to
> settle; supply it and nobody needs to retry late.

This is the identifiability vise from `FINDINGS.md` in a new dress. It is not a
tuning problem: the window size was swept and the outcome does not move, because
the engine never enters the region where the window matters.

## Two findings worth keeping

**The Opus-3b engine is strictly more robust than our own shipped reference.**
On `window-expiry`, `v2ref` (`solution/files/`) breaks `exactly_once` while
`opus3b` passes. The agent's solution handles a bounded window better than the
reference we ship, without having been asked to. That is the second time this
project has found the agent's implementation more complete than the author's —
the first was `presumed_executed` in the v2 trial-1 engine.

**A process note.** Two of the three gate runs were wasted on my own bug:
`dedup_window=0` read as falsy and disabled the mechanic instead of making it
maximally tight, so `expired_calls=0` meant "never fired", not "never expired".
The tell was there in the output from the first run and I retuned twice before
reading it. Check that the mechanism fired before interpreting a null result —
the same lesson `results/14` recorded when crash points silently never fired.

## Verdict

**v3 bounded-idempotency-window: dead.** Killed in under three hours for the
cost of a rig, with no build and no model trials.

Kill criteria hit:
- *"If Opus 3b passes, kill v3."* — it passes.
- *"If no correct reference passes, kill v3 as unfair."* — in the version where
  the trap fires, none does.

## Preserved

```
prototype/screenH/tool_server.py     bounded-window tool with status()
prototype/screenH/tool.py            client carrying call ordinals
prototype/screenH/schedules/         window-expiry, expired-then-revoked,
                                     unknown-revoke-window
prototype/screenH/engines/           v3ref, opus3b, v2ref, e1,
                                     M-always-retry, M-never-retry
prototype/screenH/probe_v3gate.py    the gate
prototype/screenH/probe_dedup.py     the first measurement (7/7 break)
prototype/screenG/probe_v3.py        candidate 2, dead: per-subject ordering
```

Candidate 2 (a superseded action crossing after its replacement) was gated first
and died immediately: **zero violations across all 18 v2 scenarios**. The
engine's supersession handling already prevents it.
