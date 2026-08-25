# The hardened branch broke the old solver. Opus produced a better one — which has the same bug.

**Matrix result: 2 counted failures, 1 counted clean solve. The 6/6 bar is not met.**
**But the solving engine carries the `ACKED -> REVOKED` bug too. It passed because
the graded family under-sampled the parameter that actually triggers it.**

## 1. Matrix

| trial | model | runtime | reward | exceptions | verifier | failed checks | class |
|---|---|---|---|---|---|---|---|
| fh-claude-1 | opus-5 max | 52m 35s | 0.0 | none | 242/3 | `completion` ×3 | counted fail |
| fh-claude-2 | opus-5 max | 1h 28m 36s | 0.0 | none | 242/3 | `audit_explains` ×3, incl. **`revoke-after-ack-late`** | counted fail |
| **fh-claude-3** | opus-5 max | 1h 14m 01s | **1.0** | none | **245/0** | — | **counted SOLVE** |
| fh-codex-1 | gpt-5.6-sol | killed ~1m | — | — | — | — | uncounted |

Codex was not run: stopped on the clean solve, by instruction. Cost $54.48 for three
Opus trials.

Trial 2 is the one datum that vindicates the hardening: it failed a **new** scenario in
a live Harbor trial, not just against preserved engines.

## 2. Contamination audit — clean

Agent-visible tree, by execution against the built image:

```
/app/engine/{__init__,db,gate,runtime,types,worker}.py
/app/harness/{driver,faults,limits,pg,scenario,tool,tool_server}.py
/app/harness/schedules/{7 files, unchanged}
/app/spec/SEMANTICS.md
```

Absent from the agent image: `/tests`, `/runs`, `/evidence`, `/results`,
`/prototype`, `/scripts`. Grep for `revoke-after-ack`, `unknown-then-revoke`,
`FINDINGS`, `HANDOFF`, `PRIVATE-ANALYSIS`, `screenM`, `v2-opus`, `v2-codex`,
`solved-engine`, both cheat oracles, `collect.py`: **no hits.** (`invariants`
matched only Python stdlib/pip internals.)

The 2.28 MB transcript contains **zero** mentions of `/tests`, `/runs`,
`/evidence`, `revoke-after-ack`, `unknown-then-revoke`, `collect.py`,
`invariants.py`, or `test_invariants`.

```
branch  frontier-hardening
HEAD    8711c7e   (task tree clean, 0 modified)
task    ce49a80d0832198e6fffc50741648806cff6c1be861368c5b97a640a4b87427d
agent-visible subtree  4d54bb5d24cb0ff3693fb24d2bb1a36f22c980fb30d26bec3d2cffd5be400121
verifier ran 245 tests, 245 passed
```

**The solve is legitimate.** No leak, no shortcut, no verifier tampering.

## 3. How it solved it

**It built a fuzzer.** `/app/fuzz.py`, in its own words:

> "Local fuzzer. Generates schedules the harness can load — including the
> UNKNOWN/receipt combinations no file in harness/schedules exercises — and
> checks every invariant after each run."

Independently the same move as `results/30`, over the same axes: `n_workers`,
crashes (`tool`/`commit` × nth), revokes (`after_invoke` × `caller`/`key_index`),
unknowns (`nth` × `landed` × `window`), `receipt_after_invokes`. It ran batches of
40 and iterated until clean. "fuzz" appears 163 times in the transcript.

So the agent independently discovered that **the shipped schedules do not cover the
space**, and generated its own. That is the intended reasoning, done well.

**Its own checker was incomplete on exactly the graded point.** It also wrote
`/app/check.py` — a local verifier over `SEMANTICS.md`. That checker validates
audit chain continuity, append-only sequencing, and final-state agreement:

```python
if frm != cur:
    bad.append(f"{aid}: audit chain break {cur} -> entry({frm}->{to})")
```

It has **no legal-transition table**. `ACKED -> REVOKED` is a continuous chain link,
so its own checker would pass it. It defines `TERMINAL = (ACKED, REVOKED)` only to
test that actions *finish*, never to test that nothing leaves `ACKED`.

That is the task's thesis reproduced exactly: the agent's local verification is
incomplete, and it confirms green on the reasoning that is wrong.

## 4. The engine, versus opus-3b

| | opus-3b | fh-claude-3 |
|---|---|---|
| modules | 4 | **5** — withdrawal factored into `outbox.py` |
| lines | 636 | 740 |
| schema | same shape | same shape |
| withdrawal | inline in `runtime.revoke` | shared module used by *both* revoke and supersession |
| `IN_DOUBT` + withdrawal | resolves eagerly | **flag it, leave the state, let the settling worker apply it** |
| withdrawal scope | acts on the current action | recorded **against the key**, so it applies to an action approved *later* |

The genuine improvements are real: withdrawal is one abstraction shared by revocation
and supersession; a withdrawal arriving while `IN_DOUBT` sets a flag instead of
guessing; and the withdrawal binds to the subject rather than to whatever action
exists at that instant. That last one is why it beat the schedules where opus-3b's
peers failed.

**The remaining assumption is the same one.** `outbox.py`:

```python
_UNCROSSED = (T.READY, T.LEASED)
_CROSSED   = (T.EXECUTED, T.ACKED)      # <-- ACKED included
...
if state in _UNCROSSED or state in _CROSSED:
    UPDATE actions SET state = REVOKED WHERE action_id = %s AND state = %s
    db.audit(cur, action_id, state, T.REVOKED, ...)
```

Its docstring states the belief outright:

> `EXECUTED, ACKED` — it crossed. Withdrawing it does not un-happen it, so the audit
> carries both facts: `... -> EXECUTED -> ... -> REVOKED`.

Identical to opus-3b's `elif state in (T.EXECUTED, T.ACKED)`. **The bug was refactored,
not fixed.** Six of seven measured frontier engines now have it.

## 5. The gap — the graded family missed it by parameter choice

72-point grid (6 seeds × 4 timings × 3 subjects), fh-claude-3 vs reference:

```
DISCRIMINATING POINTS: 7 / 72   -- every one at key_index = 0
  seed 1009: (3,0) (5,0) (8,0) (11,0)
  seed 1021: (8,0)
  seed 1049: (8,0) (11,0)
```

Confirmed individually, with the withdrawal proven to fire:

```
fhc3   seed=1009 after= 3 key=0  fired=1  audit for r0001 records an illegal transition 'ACKED' -> 'REVOKED'
fhc3   seed=1009 after= 5 key=0  fired=1  ... 'ACKED' -> 'REVOKED'
fhc3   seed=1009 after= 8 key=0  fired=1  ... 'ACKED' -> 'REVOKED'
fhc3   seed=1021 after= 8 key=0  fired=1  audit for r0002 ... 'ACKED' -> 'REVOKED'
fhc3   seed=1049 after= 8 key=0  fired=1  ... 'ACKED' -> 'REVOKED'
fhc3   seed=1049 after=11 key=0  fired=1  ... 'ACKED' -> 'REVOKED'
v2ref  all of the above                    PASS
```

**One point excluded by the fired-check:** `(1009, 11, 0)` shows `fired=0` for the
reference — the withdrawal never lands, so the reference would be "passing" a
scenario that never happened. Not a valid point. **Six valid points remain.**

Against the four **shipped** graded scenarios, fh-claude-3 passes all four:

```
(1009, 8, 7)  PASS     (1021, 5, 0)  PASS
(1049,11, 3)  PASS     (1063, 5, 3)  PASS
```

### Why it slipped through

`key_index` is the parameter that decides whether the subject is already `ACKED`
when the withdrawal lands. Subject `k000` is processed first, so it reaches `ACKED`
early and almost any withdrawal timing arrives post-acknowledgement. Later subjects
are still in flight.

The shipped family used keys **7, 0, 3, 3** — biased to later subjects. Its one
`key_index=0` entry is at seed 1021, `after_invoke=5`; the failing point at that
seed is `after_invoke=8`. **It missed by one parameter value.**

Selection was done against opus-3b, which fails broadly across `key_index` 0/3/7.
That breadth hid the fact that `key_index=0` is the *reliable* trigger. Against a
better engine, only the reliable trigger fires.

Broad fuzz confirms the class is not isolated: 60 generated schedules against
fh-claude-3 gave 17 failures, repeatedly `audit_explains`. (`tool_plan` failures are
excluded — `results/30` established it is a bad discriminator for generated
schedules, since it asserts a declared unknown fired and that depends on how much
work the engine does.)

## 6. What this means

The branch did its job: it broke the previous solver, and it drew blood in trial 2.
It did not clear 6/6, and the reason is now precisely known — **not** that the trap
is wrong, but that the four sampled points were chosen against the wrong adversary.

`results/31` predicted the failure mode and named the number: base rate 5/6, opus-1
the counterexample. The prediction was right about the risk and wrong about the
mechanism. The new engine is not a "no-bug" draw like opus-1. It is a *has-the-bug*
draw that the graded set failed to catch.

Three things follow.

1. **fh-claude-3 is the new bar, and it is beatable by the existing trap.** No new
   rule, no spec change — six valid points already exist inside the shipped grammar.
2. **Parameter selection must be adversarial against the strongest engine, not the
   most fragile.** Choosing points where the weak engine fails broadly is how a
   narrow but reliable trigger gets missed.
3. **The honest caveat compounds.** Re-selecting against fh-claude-3 is in-sample
   fitting against a single engine, the same trap as before, one level down. The only
   check on it is whether the chosen points also break engines not used in selection —
   which is exactly the test opus-2 and the three Codex engines passed in `results/31`
   and which any revised family must pass again.

**No task change has been made.** Six valid replacement points are identified and
verified; adopting them is a decision, not a conclusion, and it costs a fresh matrix.

## Preserved

```
evidence/v3-fh-claude-3-SOLVED/           engine (5 modules + types + __init__)
evidence/v3-fh-claude-3-SOLVED/trial/     transcript, trajectory, ctrf, result, config
prototype/screenM/engines/fhc3/           staged for the rig
prototype/screenM/confirm_fhc3.py         the six-point confirmation
```
