# v2 state-space fuzzing: a surviving candidate

**Status: SURVIVES. Searching the existing parameter space found a schedule the
engine Opus submitted fails and the reference passes — with no new rule, no new
spec, and no new mechanism.**

Stopped before any paid trial, per instruction. Build plan at the end.

## Why search instead of design

Seven mechanism candidates died (`results/23`–`29`). The synthesis was that v2's
difficulty comes from **combinatorial coverage**, not from any single rule — and
that a second barrier should be another *route into the existing decision*, not
another decision.

The eighteen graded scenarios were hand-picked by intuition, and this project has
repeatedly measured that intuition to be optimistic. Nobody had ever asked
whether a point in the *existing* grammar breaks the solving engine. So: generate
schedules from the shipped grammar and use opus-3b as the adversary.

This is explicitly within the shipped contract. `instruction.md` already says the
invariants hold *"for every seed and schedule the harness can generate, not only
the ones in `/app/harness/schedules/`."*

## Method

Random schedules over the existing parameters — shape, seed, key count, worker
count, crash points (`tool`/`commit` × nth), unknown outcomes (nth × landed ×
window), withdrawal timing (after_invoke × caller/key), receipt delay. Run
against opus-3b; every failure then re-run against the reference and classified.

## Smoke run: 40 schedules

```
opus3b: pass=24  fail=16  error=0
mechanisms fired in: {crashes: 28, revokes: 32, unknowns: 22}
```

Classified against the reference:

```
CANDIDATE (ref passes, opus3b fails)  7
both-fail                             9
```

The `both-fail` group is mostly `tool_plan`, and **that check turned out to be a
bad discriminator for generated schedules**: it asserts a declared unknown
actually fired, but whether call #9 is ever reached depends on how many calls the
engine makes. An engine that does less work trivially "fails" it. Excluded from
classification; noted here because it would have manufactured false positives.

## The finding

Every real candidate is the same failure:

```
audit for r0011 records an illegal transition 'ACKED' -> 'REVOKED'
```

**This is the exact failure class Codex hit in all three of its counted trials.**
opus-3b has it too. It simply never fires in the eighteen shipped scenarios.

Cause, visible in the source. opus-3b's `runtime.revoke`:

```python
elif state in (T.EXECUTED, T.ACKED):
    cur.execute("UPDATE actions SET state = %s ...", (T.REVOKED, aid))
    db.audit(cur, aid, state, T.REVOKED, None, epoch, "revoked_after_execute")
```

It withdraws an action that has already been acknowledged. `LEGAL[ACKED]` is the
empty set — acknowledgement is terminal. The reference's `cancel_live` selects
only `READY, LEASED, IN_DOUBT`, which is why it never does this.

## The minimized schedule

Greedy reduction while preserving discrimination. It shrinks to **one event**:

```json
{"n_workers": 2, "crashes": [], "unknowns": [],
 "revokes": [{"after_invoke": 8, "key_index": 7}],
 "receipt_after_invokes": 4}
```
`seed=1009, keys=12`

No crashes. No unknown outcomes. A single withdrawal, arriving after the eighth
call — by which time that subject's action has already been acknowledged.

```
opus3b : FAILS audit_explains
v2ref  : PASS
opus1  : PASS
opus2  : FAILS audit_explains
e1     : PASS
```

## Robustness

The concern with any fuzz hit is that it is a seed lottery. It is not. Sweeping
the minimal shape over 72 points (6 seeds × 4 withdrawal timings × 3 subjects):

```
opus3b   pass=53 fail=19   audit_explains = 19/72   (26%)
v2ref    pass=72 fail= 0   audit_explains =  0/72
opus2    pass=60 fail=12   audit_explains = 12/72
opus1    pass=72 fail= 0
e1       pass=72 fail= 0
```

Nineteen independent points where the solving engine fails and the reference
never does. Not a lottery — a region.

## Classification

**Candidate survives**, on every criterion set before starting:

- reference passes — 72/72
- opus-3b fails existing invariants — 19/72, on `audit_explains`, an invariant
  that already ships
- schedule expressible under existing `SEMANTICS.md` — withdrawals and timing are
  existing mechanics; nothing new was added
- not a harness bug — the reference and two other engines pass the identical
  schedules; only engines that write `ACKED -> REVOKED` fail
- not feature-absence — opus-3b *has* withdrawal handling; it applies it to a
  terminal state
- not a shallow fix in the trivial sense — the fix is one clause, but the
  *insight* is that acknowledgement is terminal and a late withdrawal changes
  nothing, which is precisely what five of six frontier engines got wrong

## Base rate across measured engines

| engine | `ACKED -> REVOKED` bug |
|---|---|
| opus-1 | no |
| opus-2 | **yes** |
| opus-3b (solved v2) | **yes** |
| codex-1 | **yes** |
| codex-2b | **yes** |
| codex-3b | **yes** |

**Five of six** counted trial engines have it.

## What this implies, stated carefully

If the graded set included one scenario from this region, opus-3b — the only
engine that passed v2 — would have failed. Opus trials 1 and 2 already failed on
`completion`, so the counted Opus matrix would have been **3/3 failures**, and
with Codex already at 3/3 the standard bar would have been **6/6**.

That is what the evidence supports. What it does **not** establish:

- A fresh Opus trial produces a *new* engine. It may or may not carry this bug.
  The base rate is 5/6, not 6/6 — opus-1 did not have it.
- This has not been run through Harbor. It is a local measurement against
  preserved engines.
- Adding a scenario changes the artifact, so **every trial would have to be
  re-run**. The current 5/6 record does not transfer.

## Fairness: superseded — see `results/31`

> **CORRECTION.** The recommendation below is wrong. A full audit against
> `SEMANTICS.md`'s own normative preamble (`results/31` §1) shows the
> terminal-`ACKED` rule *is* already stated: §4's state machine is declared
> complete and gives `ACKED` no outgoing transition, §6 names `EXECUTED` then
> `REVOKED` as the one post-execution withdrawal path, and §9 forbids recording a
> transition that did not occur. **No spec change was made or is needed.** Kept
> below as written for the record.

## Fairness: one spec item to tighten first

`SEMANTICS.md` §4 draws the state machine with `ACKED` terminal and shows
`REVOKED` only from `READY|LEASED`; §6 describes the executed-then-withdrawn
path. A careful reader concludes acknowledgement is terminal — but it is implied
rather than stated, and five of six engines missed it.

Before shipping this, §6 should state the obligation explicitly: *an acknowledged
action is finished, and a withdrawal arriving afterwards changes nothing about
it.* That is an obligation, not a recipe — it says what must hold, not what to
implement — and it removes the only fairness objection without removing the trap,
because the trap is that engines do not think about the case at all.

## Build plan (not executed — stopping before trials as instructed)

1. Tighten `SEMANTICS.md` §6 as above. Re-sync baseline.
2. Add 2–3 scenarios from the 19-point discriminating region to `collect.py`'s
   graded set, chosen for different seeds and withdrawal timings so the region is
   sampled rather than a single point.
3. Re-run gates: static checks, oracle, nop, both cheat oracles. Reference must
   stay 100%; nop and cheats must stay 0.
4. Re-verify all five preserved engines: reference passes, opus-3b and opus-2 now
   fail, opus-1 and e1 keep failing for their existing reasons.
5. Only then the matrix — and it is a **full** re-run, 6 standard trials plus 2
   cheat, because the artifact changed.

Estimated cost: roughly a day of wall clock for the matrix on subscription, plus
a few hours of build.

## Preserved

```
prototype/screenM/fuzz.py         schedule generator + runner
prototype/screenM/classify.py     candidate / reference-bug / both-fail
prototype/screenM/minimize.py     greedy schedule reduction
prototype/screenM/robust.py       72-point robustness sweep
prototype/screenM/engines/        opus3b, v2ref, opus1, opus2, e1
prototype/screenM/hits.json       raw fuzz hits
prototype/screenM/classified.json classified hits
prototype/screenM/minimized.json  the one-event schedule
```
