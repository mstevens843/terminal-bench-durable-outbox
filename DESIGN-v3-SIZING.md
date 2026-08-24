> **HISTORICAL, AND NOT THE v3 REFERRED TO ELSEWHERE.** This is an early sizing
> pass for a multi-component *settlement* design that was killed before any code
> was written. It is unrelated to the v3 candidate gated and killed in
> `results/23-v3-bounded-idempotency-window-gate.md`, which concerns a bounded
> idempotency window on the durable-outbox task. Kept only as part of the
> design-cycle record.

# v3 sizing pass: multi-component settlement system

Not a build. A sizing argument that has to survive attack before a line is written.

## The lesson being applied

Seven designs failed the same way: each let the agent generate labelled data and
self-verify cheaply, from a written spec or from a runnable artifact. All seven
were also **small** - 150 to 400 lines of solution, 3 to 8 expert-hours, which
Opus compresses into 30 to 40 minutes.

The untried lever is the one the contributing guide sanctions: **richer
environment, state crossing component boundaries.** Not volume. Not more rules.

## The trap this must avoid

**Distributed implementation does not help if the semantics are compact.** v2's
reference replayer is about 100 lines. An agent that understands the semantics
can implement them in whatever shape it likes, so spreading the same semantics
over five files changes nothing. This is the failure mode that would make v3
another wasted cycle, and it is the thing the sizing pass has to rule out.

Scale is only real if the **interactions** between subsystems are where the
difficulty lives, not any single subsystem.

## Components

| component | role | agent-editable |
|---|---|---|
| `ingest/` | feed intake, dedup, frame ordering | yes |
| `core/` | canonical history, ledger, cost basis, PnL | yes |
| `recon/` | reconciles internal ledger against external wallet snapshots | yes |
| `audit/` | append-only journal, compensating entries | yes |
| `api/` | as-of and position queries | yes |
| `harness/` | feed generation, fault schedules, drivers | read-only |

The genuinely new component is `recon/`. Everything else exists and is proven
buildable, because v2.1 is those components minus `recon` and `api`.

## The invariants, and their tensions

The claim is not "N independent things must be right". It is that these pull
against each other, so a fix for one is a plausible break of another.

| # | invariant | tension with |
|---|---|---|
| I1 | final ledger equals a serial replay of confirmed canonical history | I6 |
| I2 | `as_of(account, h)` correct for every confirmed height | I6, I10 |
| I3 | journal is append-only; retraction produces compensations, never deletions | I5, I11 |
| I4 | fees and realized PnL applied exactly once per canonical event | I5, I12 |
| I5 | recon converges the internal ledger to an external snapshot | **I3, I4, I7** |
| I6 | reconciling a frame costs work proportional to what it changed | I1, I2 |
| I7 | a crash leaves nothing or everything | **I5** |
| I8 | concurrent replicas produce one serial outcome | I6, I7 |
| I9 | queries never observe torn state | I8 |
| I10 | compensation is applied top-down | I2 |
| I11 | every recon adjustment is attributable in the audit trail | I3, I5 |
| I12 | an event retracted then republished at a new revision is not double-counted | I4, I5 |

The load-bearing new tensions are **I5 against I3/I4/I7**: reconciliation has to
correct the ledger toward an external source of truth, while the audit trail
stays append-only, fees stay exactly-once, and the crash boundary now spans two
subsystems rather than one.

## The question this pass must answer

**Why can Opus not solve this by writing a 200-line simulator?**

This is the crux, and I do not consider it settled. Honest statement of both sides:

*For the design.* The verifier grades the running system under fault injection
that crosses component boundaries. A crash between a core commit and a recon
adjustment is a state a pure simulator does not model. I5 and I7 together have no
compact functional description, because correctness depends on which of two
subsystems committed first.

*Against the design.* v2 was already a settlement engine with reorg, crash and
concurrency, and Opus solved it in 37 minutes. Adding two components and four
invariants may move solve time from 40 minutes to 70, not from 40 minutes to
failure. Nothing in the seven-cycle record supports the assumption that
difficulty scales with component count.

I do not have evidence for the "for" side yet. That is what Step 0 is for.

## Step 0: screen the new tension only

Do **not** build the system. The whole point of seven cycles is that building
before screening is what costs days.

`recon/` plus I5, I11, I12 is the only genuinely new content. It bolts onto the
existing, green v2.1 as one additional component. The screen:

1. Add an external-snapshot feed and a recon worker to a scratch copy of v2.1.
2. Add three invariants to the verifier: convergence (I5), audit attribution
   (I11), no double-count across retract-republish (I12).
3. Crash schedules that fire **between** the core commit and the recon
   adjustment, so I7 spans two subsystems.
4. One reference solution, to prove it is solvable.
5. Three fresh-agent mini-trials on the composed task.

**Kill if 2 of 3 agents solve it.** Proceed to the full five-component build only
if agents produce plausible implementations that satisfy correctness and miss a
cross-component invariant.

Estimated Step-0 cost: 4 to 6 hours, reusing the harness, fault injection, work
meter, cheat oracles and gate pipeline already built and green.

## Constraints carried into the build

1. No single file contains the answer.
2. No reference replayer or oracle in the agent image.
3. No dense numeric hill-climb signal; budget reporting stays outcome-only.
4. Visible local checks exist but do not cover the hidden invariant matrix.
5. The intended failure is "plausible complete implementation misses one
   cross-component invariant", never a timeout.
6. Every rule stays stated and fair; only the implementation challenge is
   distributed.

## Expert time

The claim to defend is ~8 hours: roughly 1,200 to 1,500 lines across five
components, where an expert who knows the design still has to get the recon and
crash-boundary interaction right. If the sizing pass concludes an expert finishes
in 3 hours, the design is dead on arrival and should not be built - that number
has been wrong in every previous cycle and is the one to be most sceptical of.
