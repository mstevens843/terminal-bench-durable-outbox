# F1 gate: replay-sufficient action log

**Status: DIES at Step 0. The Opus-3b log is already fully replay-sufficient.**

## The candidate

An audit service must reconstruct agent/wallet state from the action log alone —
regulatory replay, disaster recovery, dispute resolution. The thesis was that
opus-3b's log is *causally* correct (measured 33/33 in `results/25`) but not
necessarily *replay-sufficient*: two distinct histories might collapse onto the
same log while requiring different final states.

Causal correctness and replay sufficiency are genuinely different properties, and
the engine had never been asked for the second. That made it worth one run.

## Step 0

A deliberately naive reducer folds the engine's append-only audit into a
reconstructed world. It knows only that entries are ordered and carry
`(action_id, from, to, detail)` — it invents no domain rules, so it cannot
smuggle in knowledge the log lacks.

Run over the eighteen v2 scenarios, 220 actions:

```
Q1 final status reconstructable      : 220 ok / 0 mismatched
Q2 crossing (log vs tool ledger)     : 220 ok / 0 mismatched
Q3 unknown-resolution has a cause    : 193 ok / 0 blank
Q4 distinct worlds sharing one trail : 0

detail vocabulary: {approved: 220, leased: 262, calling: 193, receipt: 192,
                    acked: 190, superseded_by: 27, revoked_after_execute: 3,
                    lease_expired: 61, revoked_before_execute: 1}
IN_DOUBT resolutions: {(EXECUTED, receipt): 192, (REVOKED, revoked_before_execute): 1}

MECHANISM FIRED: True
```

Every question comes back clean:

- **Q1** — final status folds exactly out of the log for all 220 actions.
- **Q2** — the log's account of whether an action crossed matches the **tool's own
  ledger** for all 220. This is the important one: the log is not merely
  self-consistent, it agrees with the world.
- **Q3** — every one of the 193 `IN_DOUBT` resolutions carries a cause, and the
  causes are specific: 192 resolved by receipt, 1 revoked before crossing.
- **Q4** — **zero collisions.** No two distinct worlds `(final_state, call_count)`
  share an audit trail. The very thing the candidate was built on does not occur.

The vocabulary shows why. The engine already logs `calling:<idem>` before the
call, `receipt:<outcome>` on resolution, `superseded_by:<req_id>` with the
superseding request named, `lease_expired` for lapses, and distinguishes
`revoked_before_execute` from `revoked_after_execute`. That is an event log, not
a state dump — the distinction the `M-over-snapshot` mutant was meant to punish
is one the engine already respects.

## Why this is a clean kill, not the additive-feature trap

The fairness discipline required that F1 survive only if the log were *plausible
but lossy*. It is neither lossy nor missing a feature: the information is
**present and correct**. No mutants were built, because there was nothing for a
correct reference to do that the engine does not already do.

This is the same death as per-subject ordering (`results/25`) and audit causality
(`results/25`): the engine already handles it. Cost: one scenario run, about
twenty minutes.

## Note on the design of the check

`check_audit_explains` in the shipped verifier already requires the audit chain
to terminate in the reported state, so Q1 was partly guaranteed by construction.
Q2 and Q4 were not — Q2 compares the log against the tool's independent ledger,
and Q4 asks whether the trail *distinguishes* worlds rather than merely
describing one. Those were the load-bearing questions, and both came back clean.

Proceeding to F2.
