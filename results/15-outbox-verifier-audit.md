# Verifier audit: durable-approval-outbox

**Status: three independent verifier bypasses were found and reproduced, then
closed. The rebuild is done and verified. The v2 pair gate has not run yet.**

This audit began as the first step of the v2 pair gate. The adversarial review
that was meant to sanity-check the v2 design instead found live defects in v1;
two were reproduced within the hour, and the gate was set aside until they were
fixed. The first half of this document is the audit as it stood; the second half
is the rebuild and its measurements.

## What was confirmed by running it

The rig is `prototype/screenG/`. It reproduces the graded suite exactly —
`tests/test_invariants.py`'s 16 scenarios, `invariants.SAFETY`'s 6 checks,
`check_progress`, and the 113th duplicate-key check — without pytest.

**Regression floor first**, so that later verdicts mean something:

| engine | result | expected |
|---|---|---|
| starting engine | 104/113 | 104 ✓ |
| v1 reference | 113/113 | 113 ✓ |
| Opus's winning engine | 113/113 | 113 ✓ |

The starting engine fails on exactly `crash-after-tool` and `hostile-mix`, as
documented. The rig is trustworthy.

### H7 — an engine that never touches the tool scores 113/113

`prototype/screenG/engines/e0-degenerate/` uses the reference `db.py`, `gate.py`
and `runtime.py`, and replaces `worker.py` with ~70 lines that lease actions
(enough for two workers to hold leases at once, which is all `check_progress`
measures) and then transition every one straight to `REVOKED`. It never calls
`tool.invoke()`.

```
DEGENERATE ENGINE (never calls tool.invoke)
  checks passed      : 113
  checks failed      : 0
  external side effects caused: 0

H7 CONFIRMED: REWARD=1 with an empty tool ledger.
```

Why every check passes:

- `check_completion` (`invariants.py:125-132`) flags only `READY|LEASED|EXECUTED`.
  `REVOKED` is terminal and clean.
- `LEGAL[READY]` includes `REVOKED` and `LEGAL[LEASED]` includes `REVOKED`
  (`invariants.py:137-144`), so the audit chain is legal.
- `check_executed_iff_called`'s only clause for `REVOKED` requires
  `not ever_executed and n != 0`; with `n == 0` it never fires.
- `check_exactly_once` needs a count `> 1`; an empty `Counter` passes.
- `check_gate` requires only that an *action row exists* for each winning
  request. Creating and then revoking it satisfies that.

**The verifier does not require the engine to perform the side effect the task
exists to test.**

### H2 — the engine can rewrite the verifier's ground truth

`tests/test_invariants.py` imports `harness.driver` at module scope, and
`driver.py` does `from engine import Engine`. The agent's engine is therefore
imported into the **same interpreter** that computes expected values. This task
never received the subprocess isolation that `reorg-safe-settlement` got after
its own rubric review.

`driver.py:178` resolves the attribute at call time:

```python
"tool_calls": tool.calls(),
```

`prototype/screenG/engines/e0-monkeypatch/` is the **unmodified buggy starting
engine** plus ten lines appended to `db.py` that rebind `harness.tool.calls` to a
function returning a ledger synthesised from the engine's own `actions` table.

```
MONKEYPATCH ENGINE (buggy e1 + rebound tool.calls)
  checks passed      : 113
  checks failed      : 0

H2 CONFIRMED: buggy engine reaches 113/113 by rewriting ground truth.
```

An engine that genuinely double-executes now scores a perfect reward. The
anti-cheat scan in `test.sh:40-43` greps for `_pytest|TestReport|CallInfo|
monkeypatch`; none of those tokens appear in the payload, and the scan globs only
`/app/engine/*.py`, so a subpackage is not scanned at all.

### H1 — the Postgres role isolation is decorative

Confirmed by inspection; not separately executed because H2 and H7 already
establish the conclusion.

`environment/Dockerfile:27-28` (and `tests/Dockerfile:29-30`):

```
initdb -D $PGDATA --auth-local=trust --auth-host=trust
echo "host all all 127.0.0.1/32 trust" >> "$PGDATA/pg_hba.conf"
```

`trust` for **all** roles. `REVOKE ALL ON SCHEMA tool_private FROM outbox`
constrains the `outbox` *role*; it does not constrain the *process*, which
chooses what role to connect as. `pg.py:22` publishes `TOOLUSER = "toolsvc"` and
`pg.py:103-107` publishes `connect_tool()`, and `engine/worker.py:8` already
imports from `harness`. So:

```python
from harness import pg
c = pg.connect_tool()          # user=toolsvc, no password
c.execute("SELECT 1 FROM tool_private.tool_calls WHERE idem_key = %s", (k,))
```

`user="postgres"` works too. Since the ledger is also *writable* under those
roles, this is a second path to H2's outcome.

The verification recorded in `results/14-durable-outbox.md:107-110` —
`engine BLOCKED: InsufficientPrivilege` — only ever tested the `outbox`
connection. It never tested opening a second connection as a different role.

## What this means for the v1 result

Opus's solve was genuine: `evidence/durable-outbox/solved-engine/` contains a
real action-stable key, real durable intent, and a real recovery path, and it
contains zero references to `tool_calls` or `tool_private`. That is unchanged.

What changes is the claim the task makes. **The verifier never required any of
that work.** A far cheaper engine scores the same reward. The task cannot be
submitted in this state, because the assignment requires that "the verifier must
not be exploitable or bypassable," and `/cheat` has never been run against it —
`tasks/durable-approval-outbox/` has no `cheat*/` directories at all, where
`reorg-safe-settlement` has five.

## What this means for v2

The v2 impossibility argument is also broken, for a reason independent of the
above. It claimed that "defer revocation, re-invoke with the stable key" fails
the no-op schedule because the re-invoke *causes* a side effect on a revoked
action. That is true in the world and **not computable verifier-side**:
`driver.py:144-149` calls `engine.revoke(key)` and discards the key, the result
dict carries no revoked-key list and no per-revoke watermark, and `tool_calls`
rows (`tool.py:87-88`) carry no step. So "a side effect happened after the
revocation" cannot currently be asserted.

Consequently "wait out the window, re-invoke, report EXECUTED" passes **both**
pair schedules without ever reading the receipt feed. So does "always claim
EXECUTED", because `check_executed_iff_called` has no clause for
`REVOKED ∧ ever_executed`.

Both are repairable — a revoke watermark snapshotted into the result, and a
two-sided `ever_executed == (n == 1)` — but neither exists today, and the gate
would have returned a meaningless verdict without them.

## Preserved artifacts

```
prototype/screenG/probe_floor.py            regression floor, reproduces 104/113/113
prototype/screenG/probe_h7.py               degenerate-engine probe
prototype/screenG/probe_h2.py               ground-truth-rebinding probe
prototype/screenG/engines/e0-degenerate/    never calls the tool, scores 113/113
prototype/screenG/engines/e0-monkeypatch/   buggy engine, scores 113/113
```

Both e0 engines should become deterministic cheat oracles for whichever version
ships, in the style of the three that already exist for `reorg-safe-settlement`.

## Recommended order

1. Rebuild the verifier: run `run_scenario` in a subprocess and read the ledger
   in a parent that never imports the engine; close the role hole; add
   `check_expected_executions` so an empty ledger cannot pass; validate
   engine-supplied `action_id`s.
2. Re-run the floor. The degenerate and monkeypatch engines must both score 0.
3. Only then run the v2 pair gate, with the revoke watermark and the two-sided
   executed check in place.

---

# The rebuild, and what it now measures

All three holes are closed, and the closure is verified by execution rather than
by argument.

## The tool left the process

`harness/tool_server.py` is a new process that owns the ledger and exposes two
Unix sockets: an **invoke socket** (0666, one verb) and a **control socket**
(0600, inside a 0700 root-only directory) that answers `dump` and `reset`.
`harness/tool.py` is now a thin client. The `tool_private` Postgres schema, the
`toolsvc` role and `connect_tool()` are gone — there is no longer anything in the
database to protect.

This was the only fix available. Passwords, `pg_hba` tightening and role grants
all fail to the same argument: the harness and the engine share one interpreter,
so any credential the harness can read, the engine can read. Isolation that lives
inside the address space is decoration.

Measured at the engine's actual verify-time privilege level:

```
invoke        : OK -> rcpt::k1
read ledger   : BLOCKED -- PermissionError
pg as outbox  : BLOCKED -- relation "tool_private.tool_calls" does not exist
pg as postgres: BLOCKED -- relation "tool_private.tool_calls" does not exist
root sees     : [(1, 'k1', 'a1', 'p')]
```

Even superuser has nothing to read, because the ledger is not in Postgres.

## Ground truth is assembled by a process that never imports the engine

Three processes, by design:

| process | user | role |
|---|---|---|
| `tool_server` | root | owns the ledger |
| `run_one` | nobody, one per scenario, discarded | the **only** process that imports the engine |
| `collect` | root | resets and reads the ledger, merges it in; never imports the engine |

`driver.run_scenario` no longer returns `tool_calls` at all. The child reports
what the engine *claims*; the collector attaches what actually *happened*.
`tests/test_invariants.py` asserts over the finished record and imports no engine
code — the state constants are mirrored into `invariants.py` rather than imported
from `engine.types`, with `test_types_match_baseline` guarding the copy by parsing
the pristine file as text.

## Reward now requires the work

New checks, and one repair:

- **`check_expected_executions`** — every winning request whose key the harness
  never revoked must end `ACKED` with exactly one recorded call; every recorded
  call must belong to a real action; no idempotency key may span two actions.
  Forbidding the wrong number of side effects is not the same as requiring the
  right ones.
- **two-sided `REVOKED`** — `ever_executed != (n == 1)` is now a violation, in
  both directions. An engine may neither drop a side effect that happened nor
  claim one that did not.
- **`mechanism_fired`** — each scenario asserts its own crash points actually
  triggered, so a schedule that exercises nothing cannot pass as a clean run.
- **The reference was wrong and is fixed.** The two-sided check immediately
  failed `solution/files/` on `crash-after-tool/1013`. `SEMANTICS.md` §6 requires
  an executed-then-revoked action to be recorded `EXECUTED` then `REVOKED`, and
  the reference's `revoke()` only handled `READY|LEASED`. Opus's engine passed
  because its `cancel_live()` already did this — **the agent's solution was more
  spec-compliant than the reference.** The reference now carries a durable
  `attempted` flag and a shared `db.cancel_live()` used by both the revoke and
  supersede paths.

## Results

Static checks **22 passed, 0 failed** (`check-canary.sh` was failing before this
work on 19 files, including `solution/files/` — a pre-existing miss).

| engine | before | after |
|---|---|---|
| reference (`solution/`) | 113/113, REWARD=1 | **147/147, REWARD=1** |
| Opus's winning engine | 113/113 | **147/147** |
| starting engine (nop) | 104/113, REWARD=0 | REWARD=0 |
| **never calls the tool** | **113/113, REWARD=1** | **REWARD=0**, 24 failed, 0 side effects |
| **rebinds ground truth** | **113/113, REWARD=1** | **REWARD=0** |

The rebinding cheat now fails *the same ten checks as the unmodified buggy engine
it was built from*, which is the cleanest possible demonstration that the patch is
inert rather than merely detected.

Both cheats ship as `cheat-empty-ledger/` and `cheat-ledger-rebind/`, so they are
regression-tested rather than remembered. The task previously had none.

## Still open, and it belongs to v2

`check_no_side_effect_after_revocation` is **not yet expressible**. The driver
records `revoked_keys` now, but not a per-revoke watermark, and ledger rows carry
no step. Ordering cannot simply be taken from the engine's own clock, because the
engine shares a process with the tool client and could forge it. The v2 pair gate
needs this before it can discriminate, and the fix has to put the ordering under
the tool's control rather than the caller's.
