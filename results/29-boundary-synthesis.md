# The boundary, after seven gates

Seven candidates gated on this branch. All dead. Together they describe the
boundary precisely enough to say what a working mechanism must look like — which
is more useful than any of the individual kills.

## The seven

| # | candidate | died because | category |
|---|---|---|---|
| 1 | per-subject ordering | opus-3b already handles it — 0 violations | already-solved |
| 2 | bounded idempotency window | broke the engine 7/7, but fairness needs a hatch and a good engine uses the hatch | unfair-or-defused |
| 3 | aggregate budget | pair split correctly; the constraint makes the hatch unreachable — deadlocks the reference | unfair |
| 4 | stale policy authority | honest mutant passes; TOCTOU window reachable in 4/144 configs | no-window |
| 5 | minimal external authority | 0 unnecessary calls — the engine is already minimal | already-solved |
| 6 | audit causality | 33/33 correct attributions, more specific than required | already-solved |
| 7 | replay-sufficient log | 220/220 reconstructable, 0 world-collisions | already-solved |
| 8 | authorization justification | pair split, but brute force finds a correct proof in ~179 ops | self-verifiable |
| 9 | capability revocation closure | paper only: enumerable set closure, agent-strong | self-verifiable |

Four of them died because **opus-3b already does the thing correctly**. That is
itself a result: the engine Opus produced is more complete than four independent
attempts to find a gap in it.

## Three constraints

**1. Not epistemic.** A trap that leaves the engine unable to resolve something
locally needs an external channel for fairness. That channel is then either what
a competent engine uses *instead* of failing (candidate 2), or what the new
constraint blocks (candidate 3).

**2. Not timing.** `driver.py` advances one unit of work per `worker_step`,
single-threaded, so time-of-check and time-of-use are adjacent. Measured twice:
`M-race` fired in 0 of 5 scenarios, `M-snapshot` in 4 of 144 configurations. This
is a property of a design decision, not a law — but changing it means rebuilding
the task.

**3. Not cheaply self-verifiable.** If the answer is determined by public
artifacts and the check is a short local procedure, the agent enumerates and
verifies. Measured: a ten-line brute-forcer produced guaranteed-correct
authorization proofs on 50 of 50 instances in a median of 179 operations.

## What v2 actually is, and why it survives all three

This is the part worth carrying forward. v2's barrier is **not** epistemic and
**not** inferential in the usual sense. Everything it needs is public and
computable: `SEMANTICS.md` states the obligations in full, and an engineer can
reason out the correct handling of any *single* scenario in minutes.

It survives because of **combinatorial coverage**. The behaviour space —
schedules × seeds × fault points × outcomes × withdrawal timing — is far too
large for the agent to sample, and the graded schedules are hidden. The agent's
local self-check is therefore incomplete *not because information is withheld*,
but because it cannot cover what it already understands.

That is exactly the failure mode the research says to target: Opus wrote its own
property checker in the trial that failed, and the checker encoded its own belief
that an unresolved action was acceptable. It confirmed green on precisely the
reasoning that was wrong.

So the working mechanism is:

> **Public rules, enormous behaviour space, hidden graded region.** Difficulty
> comes from coverage, not from secrecy, timing, or computation.

## What that implies for a second barrier

The seven dead candidates all made the same mistake in different clothes: they
added a **rule** — something more to know, or a new resource to manage. Under
constraint 3, any new rule the agent can read is a rule it can implement and
verify. Under constraint 1, any rule that hides something needs a hatch.

The thing that would actually multiply difficulty is a new **dimension of the
behaviour space** in which the *existing* rules interact — more places for the
same drain decision to be reached by a different route, not a second decision
bolted alongside it.

That is a genuinely harder design problem than any of the seven, and I have not
solved it. It is also the only direction left that is consistent with all three
constraints, so it is where a next attempt should start rather than with another
mechanism.

## Cost

Seven gates, roughly fifteen hours across two sessions. Zero builds, zero model
trials, zero changes to the sealed artifact. Every kill was a measurement, and
four of them cost a single scenario run each because they were pre-tested against
the engine that actually solved v2 before anything was built.

That discipline is the transferable part. The alternative — building first — cost
two full days and a paid trial each, twice, early in the project.
