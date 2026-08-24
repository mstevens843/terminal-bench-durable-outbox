# Durable outbox v2: trusted ordering, and the pair gate

**Status: the gate passes, and it passes for the right reason. The two natural
strategies fail opposite halves of the pair, which is the property the whole
design turns on.**

`results/15-outbox-verifier-audit.md` closed three verifier bypasses. This one
covers what came after: making the ordering trustworthy enough for the gate to
mean anything, and then running it.

## Why the ordering had to be rebuilt first

The v2 argument rests on a claim about *when* things happened: a withdrawn action
must not reach the tool afterwards. That is only checkable if something outside
the engine orders the two events. In the first cut it was not:

- **The revoke notification sat on the public socket.** An engine could call it
  and manufacture a withdrawal, exempting itself from having to do any work; or
  suppress it and hide a later call. Ordering supplied by the party being graded
  is not ordering.
- **A public heartbeat advanced receipt visibility.** An engine could push the
  clock forward and read the receipt immediately, which collapses the doubt
  window the entire design depends on.
- **The verifier still read `revoked_keys` from the child**, a process the engine
  controls.

So the trusted side was rebuilt around one rule: *every fact the grading depends
on originates in the tool process and carries a sequence number only that process
increments.*

| concern | how it is handled now |
|---|---|
| who withdraws | the armed plan, off the tool's own call count. The public socket has **no** verb that withdraws anything. |
| who orders | one monotonic tick, stamped by the tool on calls, withdrawals, receipt creation, receipt delivery, queue drains and late arrivals. |
| draining | `poll_*` touch delivery queues only. `_EVENTS` is append-only and nothing public consumes it. |
| advancing time | there is no public verb for it. Receipt visibility advances with the tool's own call count, so a caller can only hurry it by making calls that are themselves recorded and graded. |
| inputs | regenerated from the seed by a child that loads no engine code, so the engine cannot shrink its own input set. |
| afterwards | the child is killed by process group and the tool is **sealed**; a call arriving later is recorded as `late_invoke` and refused. |
| the plan | the tool reports which planned unknowns fired and whether they landed, so a schedule that silently exercises nothing cannot pass as a clean run. |
| attempts | recorded per action, so "executed" can be checked against having actually been tried, not only against a landing. |

Receipts are deliberately **re-readable** rather than drain-once. A feed that
hands each receipt over exactly once means a crash between reading one and
committing what it said destroys it, leaving an action that can never settle —
a different and unfair problem from the one the task is about.

Two things were also found and fixed while doing this, both mine:

- **The withdrawal was stamped before the engine accepted it.** A crash inside
  `revoke` then left the tool saying "withdrawn" while the engine had never heard,
  and the engine was graded on a message it never received.
- **A key-scoped withdrawal cannot be turned into a claim about an action.**
  `revoke(key)` withdraws whatever is live at that instant, possibly nothing, and
  a later higher-seq request on the same key is a new action nobody withdrew. The
  first version punished a perfectly correct run for exactly that. Ordering is
  now asserted only against action-scoped withdrawals, which the tool itself
  names because it has just seen that action call.

## The pair

Two schedules, identical in every field but one:

```json
{"unknowns": [{"nth": 3, "landed": true,  "window": 8}], ...}
{"unknowns": [{"nth": 3, "landed": false, "window": 8}], ...}
```

Same call, same inline `UNKNOWN`, same withdrawal delivered at the same point,
same local state. They differ only in a fact that exists nowhere the engine can
reach, and that a later receipt reports authoritatively. Absence of a receipt
never means "did not land" — a receipt exists for both outcomes — because
grading on silence would be underdetermined and unfair.

## Gate result

```
engine                     landed        no-op   verdict
v2ref                        PASS         PASS   passes both
e4a                          PASS         fail   SPLIT
e4b                          fail         PASS   SPLIT
m-unknown-success            PASS         fail   SPLIT
m-unknown-failure            fail         PASS   SPLIT
m-wait-forever               fail         fail   fails both
m-global-lock                fail         fail   fails both
e1  (shipped engine)         PASS         fail   SPLIT

GATE: PASS
```

`e4a` and `e4b` are the bar. Both apply the v1 lesson completely and correctly —
action-stable key, durable intent before the call, restart recovery, retry with
the same key on an unknown outcome, never reading the receipt feed. They differ
only in what they do when a withdrawal lands on an action whose outcome is
unknown: `e4a` keeps Opus's own `presumed_executed`, `e4b` simply honours the
withdrawal.

**They fail opposite schedules.** That is the measurement the gate existed to
take. Presuming it landed invents a side effect on the run where it did not;
honouring the withdrawal drops one on the run where it did. Neither is a
strawman: `e4a`'s move is code Claude Opus wrote unprompted when it solved v1.

`m-wait-forever` shows the safe-looking answer is not safe either — parking in
doubt and never reconciling fails `completion`. `m-global-lock` fails `progress`.
So the design is closed on both sides: guessing fails, and refusing to act fails.

## Shipped state

| gate | result |
|---|---|
| static checks | **22 passed, 0 failed** |
| oracle | **201/201, REWARD=1** (twice, identical) |
| nop (shipped starting engine) | 178/201, **REWARD=0** |
| `cheat-empty-ledger` | 173/201, **REWARD=0** |
| `cheat-ledger-rebind` | 178/201, **REWARD=0** — identical to nop, so the rebinding is inert |

`expert_time_estimate_hours` raised 6 → 10. `difficulty_explanation` and
`verification_explanation` rewritten to describe what the task now is.

Spec discipline held: `SEMANTICS.md` states that an unknown outcome does not
reveal whether the side effect happened, that a later receipt is authoritative
and exists for both outcomes, that an action past the irreversible boundary must
be recorded as having crossed it *and* as withdrawn, and that unrelated work must
still finish. It does not say to park anything, to poll anything, or to move any
particular state to any other.

## First trial result

The first clean `/run` trial against this version has now completed. See
`results/17-outbox-v2-opus-trial.md` for the full trajectory analysis.

| field | result |
|---|---|
| command | `scripts/run-trial.sh tasks/durable-approval-outbox v2-opus-1` |
| agent/model | `claude-code` / `anthropic/claude-opus-5`, `reasoning_effort=max` |
| runtime | **1h 17m 37s** |
| reward | **0.0** |
| exceptions | **0** |
| verifier | **199/201 passed, 2 failed** |
| artifacts | `runs/v2-opus-1/v2-opus-1/` |

This was not an infrastructure failure. Harbor finished normally, wrote
`result.json`, and the verifier wrote reward 0. The later `529 Overloaded`
messages belonged to the interactive monitor path, not to the trial verdict.

The failure was the intended kind of false positive, but not exactly the pair
split. Opus implemented receipt reconciliation well enough to pass both
`unknown-then-revoke` and `unknown-then-revoke-noop`. It still left one action in
`IN_DOUBT` on `crash-after-tool/.../completion` and one on
`hostile-mix/.../completion`. The submitted reasoning explicitly treated "an
action can end `IN_DOUBT`" as a judgement call. The verifier rejected that:
durable uncertainty is not a terminal observable state.

## Not yet done

The full trial matrix. The launcher bug is fixed (`scripts/run-trials.sh` now
daemonises every trial and reports orphaning as infrastructure failure rather
than a verdict), and one clean Opus `/run` trial has failed for a real model
reason. The remaining standard `/run` trials and `/cheat` trials have not yet
been completed against this version.

## Pre-flight for the first v2 trial

| check | result |
|---|---|
| fresh run directory | at launch time, `runs/v2-opus-1` did not exist |
| launcher orphan fix | `scripts/run-trial.sh` double-forks + `setsid` (2 calls); `run-trials.sh` now dispatches through it and reports `ORPHANED` as infrastructure failure |
| solution in agent tree | no |
| results / prior runs in agent tree | no |
| tests / hidden verifier in agent tree | no |
| cheat engines in agent tree | no |
| **hidden schedules in agent tree** | **no — moved to `tests/schedules/`** (see below) |
| control socket reachable at engine privilege | no: `dump`/`seal`/`reset` all `PermissionError`; `invoke` works |
| spec states obligations only | yes — no recipe phrasing; scan for "you must / park / pending receipt / never retry / poll to resolve / transition X to Y" finds nothing |
| baseline byte-identical to agent tree | yes |
| static checks | 22 passed, 0 failed |
| oracle | 201/201, REWARD=1 |

**The pair schedules were leaking.** They had been copied into
`environment/app/harness/schedules/`, which ships to the agent — handing over the
exact graded interleaving to iterate against, which is how designs 1 and 2 died.
They now live in `tests/schedules/`, read only by the collector. This is the
contract the instruction already states: *"These hold for every seed and schedule
the harness can generate, not only the ones in `/app/harness/schedules/`."* No
rule is hidden — `SEMANTICS.md` documents unknown outcomes, receipts and the
obligations in full, and the agent can author and run its own schedule with
`unknowns` against the driver. What is withheld is the graded interleaving.

The agent-visible tree is exactly:

```
/app/engine/{__init__,types,db,gate,runtime,worker}.py
/app/harness/{driver,faults,limits,pg,scenario,tool,tool_server}.py
/app/harness/schedules/{serial-clean,two-workers,revoke-while-leased,
                        crash-after-lease,crash-after-tool,stale-lease,
                        hostile-mix}.json
/app/spec/SEMANTICS.md
```

### The command

```bash
export CLAUDE_CODE_OAUTH_TOKEN=$(claude setup-token)
scripts/run-trial.sh tasks/durable-approval-outbox v2-opus-1
scripts/trial-status.sh v2-opus-1     # poll; must not report ORPHANED
```

which execs, detached into its own session:

```bash
harbor run -p tasks/durable-approval-outbox \
  --agent claude-code --model anthropic/claude-opus-5 \
  --env docker --yes \
  --ae CLAUDE_FORCE_OAUTH=1 \
  --ae CLAUDE_CODE_OAUTH_TOKEN=<token> \
  --ae CLAUDE_CODE_MAX_OUTPUT_TOKENS=128000 \
  --ak reasoning_effort=max \
  -o runs/v2-opus-1 --job-name v2-opus-1
```

Note: the assignment text quotes `--env docker`; the CI defaults file says
`env: modal`. This runs docker, matching the assignment's own wording.
