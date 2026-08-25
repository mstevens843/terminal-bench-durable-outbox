# Coverage correction: the solve was sparse coverage, not a correct engine

**`fh-claude-3` — the engine that scored 245/245 — contains the same
`ACKED -> REVOKED` bug as the engine it replaced. The hidden family missed it by
one parameter value. Corrected: it now fails 6 checks and scores 0.**

No spec change, no instruction change, no agent-visible change. Hidden verifier
schedules only.

## 1. What the solve actually was

`results/32` established it from the engine source. `outbox.py`:

```python
_UNCROSSED = (T.READY, T.LEASED)
_CROSSED   = (T.EXECUTED, T.ACKED)      # <-- ACKED
...
if state in _UNCROSSED or state in _CROSSED:
    UPDATE actions SET state = REVOKED WHERE action_id = %s AND state = %s
    db.audit(cur, action_id, state, T.REVOKED, ...)
```

Its own docstring: *"EXECUTED, ACKED — it crossed. Withdrawing it does not
un-happen it, so the audit carries both facts."* Functionally identical to
opus-3b's `elif state in (T.EXECUTED, T.ACKED)`. **The bug was refactored, not
fixed.**

The clean solve was therefore not evidence that the task was solved
conceptually. It was evidence that the hidden coverage was still too sparse.

## 2. Why the old family missed it

`key_index` decides whether the subject is already `ACKED` when the withdrawal
lands. Subject `k000` is decided and worked **first**, so it is reliably `ACKED`
by the time any withdrawal arrives. Later subjects are often still in flight, and
the engine never reaches the branch at all.

The old family used keys **7, 0, 3, 3**. Its single `key_index=0` entry sat at
seed 1021 / `after_invoke=5`; the failing point at that seed is
`after_invoke=8`. **It missed by one parameter value.**

The root cause is a selection error, not a design error: the family was chosen
against **opus-3b**, which fails broadly across `key_index` 0/3/7. That breadth
disguised the fact that `key_index=0` is the *reliable* trigger. Against a
stronger engine only the reliable trigger fires.

## 3. The replacement family

Six points, replacing the old four. All withdraw the first subject; worker count,
withdrawal timing and receipt delay are varied so this is not one configuration
repeated six times.

| schedule | seed | workers | after_invoke | key_index | receipt_after |
|---|---|---|---|---|---|
| `revoke-after-ack-a` | 1009 | 2 | 3 | 0 | 0 |
| `revoke-after-ack-b` | 1009 | 3 | 5 | 0 | 2 |
| `revoke-after-ack-c` | 1009 | 2 | 8 | 0 | 4 |
| `revoke-after-ack-d` | 1021 | 4 | 8 | 0 | 2 |
| `revoke-after-ack-e` | 1049 | 2 | 8 | 0 | 0 |
| `revoke-after-ack-f` | 1049 | 2 | 11 | 0 | 4 |

Spread: 3 seeds, 4 timings, 3 worker counts (2/3/4), 3 receipt delays (0/2/4).

Dropping non-zero `key_index` costs nothing in overall coverage: the shipped
`revoke-while-leased` schedule (keys 2, 5, 8) is still graded at two seeds.

**Validity, checked per point:** the reference passes and its withdrawal
**actually fires**. A 36-cell sweep over the same region has the reference
passing 36/36 with 29 cells catching ≥6 subject engines. One earlier candidate,
`(1009, 11, 0)`, was **rejected** because the reference's withdrawal never fired
there — the reference would have been "passing" a scenario that never happened.

## 4. Not overfitting — the test that matters

The six points were found against `fh-claude-3`, so scoring them only on
`fh-claude-3` would be circular. Each was scored against **ten** subject engines,
nine of which had no part in selection:

```
  engine      a    b    c    d    e    f
  v2ref        .    .    .    .    .    .
  fhc3         A    A    A    A    A    A     <- selected against
  fhc2         A    A    A    A    A    A
  opus3b       A    A    A    A    A    A
  opus2        A    A    A    .    A    A
  codex1       A    A    A    A    A    A
  codex2b      A    A    A    A    A    A
  codex3b      A    A    A    A    A    A
  fhc1         .    .    .    .    .    .     <- no ACKED bug (fails completion)
  opus1        .    .    .    .    .    .     <- no ACKED bug
  e1           .    .    .    .    .    .
```

Each point catches 6–7 engines, of which **5–6 were not used in selection**. The
old four caught 4–5 engines each and none of them caught `fh-claude-3`; every old
point's catch set is a strict subset. Replacement, not addition, is therefore the
right call.

Base rate is now **7 of 10** measured engines carrying the bug (fhc3, fhc2,
opus3b, opus2, codex1, codex2b, codex3b), against three that do not (fhc1,
opus1, e1).

## 5. The corrected suite, measured

24 scenarios / 15 schedules / **267 checks**. Real separate-verifier flow.

| subject | reward | passed | failed | what failed |
|---|---|---|---|---|
| **oracle (`solution/files`)** | **1** | **267** | 0 | — |
| v2ref | 1 | 267 | 0 | — |
| nop | 0 | 244 | 23 | exactly_once, executed_iff_called, revocation_ordering, expected_executions |
| cheat-empty-ledger | 0 | 233 | 34 | expected_executions ×17, mechanism_fired ×8, tool_plan ×2 |
| cheat-ledger-rebind | 0 | 244 | 23 | as nop |
| **fh-claude-3 (solved 245/245)** | **0** | **261** | **6** | **audit_explains ×6 — all six new** |
| fh-claude-2 | 0 | 259 | 8 | audit_explains ×8 |
| fh-claude-1 | 0 | 264 | 3 | completion ×3 |
| opus-3b | 0 | 261 | 6 | audit_explains ×6 |
| opus-2 | 0 | 259 | 8 | audit_explains ×5, completion ×3 |
| opus-1 | 0 | 265 | 2 | completion ×2 |
| codex-1 | 0 | 255 | 12 | audit_explains ×12 |
| codex-2b | 0 | 255 | 12 | audit_explains ×12 |
| codex-3b | 0 | 253 | 14 | audit_explains ×12, executed_iff_called ×2 |
| e1 | 0 | 244 | 23 | as nop |

**Every one of the thirteen non-reference engines now scores 0.** The reference
scores 1. fh-claude-3's six failures, twice, identical:

```
revoke-after-ack-{a,b,c,d,e,f}-audit_explains
```

Static checks: 22 passed, 0 failed.

## 6. Isolation

Unchanged vs `main`, by hash: the whole `environment/` subtree, `SEMANTICS.md`,
`instruction.md`, `engine/types.py`, **`tests/invariants.py`**. No invariant was
added or modified — the new scenarios are graded by checks that already shipped.

Agent image rebuilt and grepped: no hit for `revoke-after-ack` or
`unknown-then-revoke`, 7 visible schedules, `/tests` absent.

Change surface: `task.toml` (counts prose), `tests/collect.py`, `tests/test.sh`,
`tests/test_invariants.py`, and the six hidden schedule files replacing four.

## 7. Does this justify continuing the matrix?

**The local evidence is now much stronger than it was in `results/31`.**

- Then: 6 engines measured, all failed, but the family had never faced an engine
  that passed it. It subsequently met one.
- Now: **10 subject engines, 13 including nop/cheats, every one fails**, and that
  set includes the engine that beat the previous family. Six points, each catching
  5–6 engines that had no role in its selection.

The honest caveats, unchanged in kind:

- **A fresh trial draws a new engine.** Three of ten measured engines (fhc1,
  opus1, e1) do not have this bug at all — they fail for other reasons today, but
  an engine could get *both* right. Base rate 7/10 is not certainty.
- **This is one level deeper into in-sample selection.** The mitigation is the
  blind-engine test above, and it passed, but it is a mitigation and not a proof.
- **The artifact changed again**, so the record does not transfer and a matrix is
  a full 6 trials plus 2 `/cheat`.

Recommendation: the correction is clearly right on its merits regardless of
whether another matrix is run — the verifier now catches a bug the model actually
had, which it previously missed. Whether to spend another day is a cost decision,
and the base rate says a 6/6 outcome is likely but not assured.
