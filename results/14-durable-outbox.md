# Design 8: durable approval outbox (concurrency and interleaving)

**Status: killed for the strict 0/6 requirement. Solved, legitimately, in about
55 minutes.**

The last structurally distinct axis. The seven prior designs died because the
solver could cheaply generate labelled data and self-verify, from a written spec
or a runnable artifact. This one targeted the remaining property: checking one
schedule gives false confidence, and the schedule space is too large to exhaust.

## The task

A durable outbox for agent tool actions. Requests arrive from providers, a
deterministic gate decides them, approved ones become actions, and a pool of
workers leases and executes them against an external tool exactly once. Workers
crash, leases expire, approvals are revoked mid-flight, deliveries duplicate.

Everything advances by explicit steps and the step number is the only clock, so
an interleaving is byte-reproducible. Crash points and revocations are placed by
**logical occurrence** ("the 2nd tool call", "the key of the 4th action ever
leased"), never by step number.

## What was proven

**The trap was real, and measured.** The starting engine derives the tool's
idempotency key from the lease epoch rather than from the action. That is a
reasonable thing to write and is correct until a worker dies between the side
effect and the local record of it: the lease expires, a peer reclaims the action
at a higher epoch, the key moves with it, the tool sees a key it has never seen,
and the side effect happens twice.

| schedule | reference | starting engine |
|---|---|---|
| serial-clean | exactly-once | **exactly-once** |
| two-workers | exactly-once | **exactly-once** |
| revoke-while-leased | under x2 | under x2 |
| crash-after-lease | exactly-once | exactly-once |
| stale-lease | under x1 | under x1 |
| **crash-after-tool** | exactly-once | **DOUBLE x2** |
| **hostile-mix** | under x2 | **under x1** |

**The false-positive profile was right.** Nop scores **104/113**, failing only
`exactly_once` and `executed_iff_called`, and only on `crash-after-tool` and
`hostile-mix`. A complete, working, plausible implementation that breaks safety
at two interleavings and nowhere else. No prior design produced this.

## Gate results

| gate | result |
|---|---|
| static checks | **22 passed, 0 failed** |
| oracle | **113/113, REWARD=1** |
| nop | **REWARD=0**, 9 failed / 104 passed |

## The trial

Two harbor runs were killed by the harness at 45 and ~26 minutes; in both cases
the **container survived** and the agent kept working. The verdict below was
obtained by copying the agent's engine out of the live container and running the
verifier on it directly, so it is **manually verified, not harbor-collected**.
A pass is conclusive either way; a fail would not have been.

**Result: 113/113, REWARD=1, at roughly 55 minutes of agent work.**

Method, from the agent's own code:

* `idem_key(action_id)` assigned at approval time and stored on the action row,
  so it is stable across every lease and restart;
* a durable intent committed before the side effect, commented *"Durable intent,
  committed before the side effect. A worker that dies..."*;
* a recovery path that recognises a prior attempt, commented *"A previous attempt
  under some epoch already recorded its intent. Drop..."*.

That is the reference design, derived independently.

**Verified legitimate:** the solved engine contains **zero** references to
`tool_calls` or `tool_private`. It did not use the privilege hole described
below, because that hole was closed before this trial ran.

## The privilege hole, found and fixed

The first (killed) trial exposed a real defect. The agent's engine contained:

```sql
SELECT 1 FROM tool_calls WHERE idem_key = %s LIMIT 1
```

It was reading the external tool's own ledger to check whether the side effect
had already happened. The whole difficulty of exactly-once is that an engine
**cannot** know that; a real external system never exposes it. With that lookup
available the problem collapses from "reconstruct atomicity across a
non-transactional boundary" into "check before calling".

The cause was inherited from the previous task's `pg.py`: the engine's role was
created with `createuser -s`, a **superuser**, so it could read anything.

Fixed with three roles:

| role | privileges |
|---|---|
| `postgres` | administrative only (create/drop database) |
| `outbox` | the engine's role, **not** a superuser |
| `toolsvc` | owns `tool_private`, with `REVOKE ALL ON SCHEMA tool_private FROM outbox` |

Verified directly:

```
engine BLOCKED: InsufficientPrivilege - permission denied for schema tool_private
tool itself sees: 1 call(s)
```

Losing that trial was net positive: without it the task would have shipped with
its central invariant nearly free.

## Three design bugs found during the build, all mine

1. **Crash points by step number fired zero crashes.** The first schedules named
   steps 14, 32 and 56; none coincided with a tool call, so `crash-after-tool`
   exercised nothing. Replaced with occurrence counters.
2. **The trap depended on lease timing.** After a crash the same worker retried
   before its own lease expired, so the epoch never changed and the bug hid.
   Fixed by modelling a restart delay, which lets a peer reclaim the action.
   `LEASE_STEPS` also had to rise to 10: at 3 the reference livelocked, because a
   lease expiring exactly when its owner's turn arrives means every worker spends
   its turn re-leasing and nothing ever executes.
3. **The liveness check was flaky.** It demanded two simultaneous lease holders
   even in runs where only one action was ever available. Now conditional on
   concurrency having been possible.

## Why it died anyway

The task still reduces to **one central insight**: the idempotency key must be
action-stable, with intent written before the call. Once that is seen, the rest
follows. Opus saw it in under an hour, twice, on both the leaky and the hardened
version.

The distinction this cycle established, and it is worth carrying forward:

> **A trap being real and a trap being hard are different things.** This design
> is the first where a plausible complete implementation demonstrably fails a
> hidden invariant while passing every obvious check. That was measured, not
> argued. It still did not make finding the fix take longer than an hour.

## Preserved artifacts

```
evidence/durable-outbox/solved-engine/   the agent's winning implementation
evidence/durable-outbox/trajectory/      full agent transcript and session logs
tasks/durable-approval-outbox/           the task, oracle-green
runs/dao-claude-1, runs/dao-claude-2     both killed harbor runs
```

## Carried forward

The next design cannot be "implement the correct system from a clear spec"
again. Eight of eight have collapsed to a single derivable central lesson. What
has never been tried is symptom-distance: a fault in a larger codebase where the
observable failure is far from the cause, there is no compact spec, and no single
insight closes it.
