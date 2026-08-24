> **HISTORICAL.** This is the design spec for `tasks/reorg-safe-settlement`, the
> earlier settlement task that was retired after Claude Opus solved it twice. It
> is kept because the progression is part of the story. The shipped task is
> `tasks/durable-approval-outbox`; see `README.md` and
> `results/19-outbox-v2-standard-matrix-status.md`.

# reorg-safe-settlement: design spec

Status: 22/22 upstream static checks. Last implementation-rubric run was 35/35,
but it predates final task text and the bounded-work redesign, so a rerun is
pending before submission. Harbor oracle 1.000, harbor nop 0.000, three cheat
oracles at 0.0, 40/40 determinism runs. Trial 1 of the original standard matrix
solved the first design, so the difficulty is being reworked; see
`results/02-run-trials.md`.

## What the task is

`/app/engine/` is a trade settlement engine. It consumes confirmation frames
from an upstream feed and maintains, in Postgres, per-account positions, cost
basis, realized PnL, fees, and an append-only journal supporting as-of queries.

The feed is hostile in four specific ways:

1. Frames arrive out of order.
2. Frames are redelivered.
3. A `retract(h)` frame invalidates every canonical event above height `h`, and
   a later `append` may reintroduce those heights with different payloads,
   reusing an `event_id` at a new `revision`.
4. Several replicas consume concurrently and any replica may be killed at a
   deterministic point and restarted.

The engine must hold four correctness invariants at once, and reconcile each
frame in work proportional to what that frame changed:

1. The ledger equals a serial replay of the canonical history.
2. `position_as_of(account, height)` is right at every confirmed height.
3. The journal is append-only, records no state the canonical history never
   passed through, and explains every ledger change.
4. Fees and realized PnL are counted exactly once across redelivery,
   retraction, replica overlap and crash-restart.
5. Reconciling a frame costs work proportional to what that frame changed, not
   to the length of the feed so far.

## Why it should be beyond the frontier

**This is the second design.** The first shipped a correct engine with six
planted defects and was solved by `claude-code` on `claude-opus-5` in 55 of its
120 allowed minutes, legitimately and on the first trial. The write-up is in
`results/02-run-trials.md`. Two things were wrong with it: the reference
implementation shipped in the agent image handed over the answer key, and more
fundamentally, six localised defects flagged by suspicious comments is a
careful-reading exercise, which the proposal rubric calls out as too easy.

The current design keeps the domain, the invariants and all the infrastructure,
and changes what is being asked.

**The starting engine is correct.** No planted defects, no misleading comments,
nothing hidden. It passes every correctness invariant. What it does is rebuild
its view of the world from every stored frame on every delivery, which is
quadratic in the length of the feed.

**The requirement added is bounded work.** Reconciling a frame must cost work
proportional to what that frame changed, not to the history so far. That single
requirement forces a redesign the agent cannot copy from anywhere, because no
correct-and-incremental implementation exists in the environment:

- the canonical state of a height has to become a lookup rather than a replay,
  which means deriving that a height is canonical exactly when its newest
  publisher is newer than the newest retraction reaching it, and indexing both;
- the confirmed frontier has to move by the distance the frame moved it rather
  than being recomputed;
- the journal has to be reconciled from the first height the frame disturbed,
  which means knowing what that height is;
- and all of it still has to hold the four correctness invariants under
  retraction, crash-restart and concurrent replicas.

The fast path is easy to get wrong in ways the correctness suite catches. My own
first incremental implementation failed 56 of 99 correctness checks: when every
live journal entry matched, it resumed applying from the start of the reconcile
window and replayed heights that were already applied. Contiguity has to be
checked in the walk and the resume point is the divergence index, not the window
start. That is the tension the task is built on, and I hit it myself.

### Measuring the budget

Work is counted in **rows read from the database**, not statements and not
seconds. Statements miss the point, because `SELECT * FROM frames` is one
statement that reads the whole history. Seconds are not reproducible across
machines, and a timeout would not count as a model failure under the assignment
in any case.

Measured, not guessed. At 400 heights:

| Engine | Rows per delivery | Result |
|---|---|---|
| starting engine (recompute per frame) | ~150 | breaches at roughly a third of the feed, **in under a second** |
| reference engine (incremental) | ~5.7 | 6,470 rows against a ~32k allowance |

The allowance sits between them with roughly 4x headroom on each side, so
neither a slightly wasteful correct engine nor a slightly frugal quadratic one
lands near the line. A breach reports the delivery it gave up on:

```
BUDGET_EXCEEDED rows=11422 budget=11275 deliveries=173 of 403
```

Correctness and scale are separate scenarios. Asserting as-of at every confirmed
height is itself quadratic in the verifier, so correctness runs at 24 heights
with all nine invariants and scale runs at 400 heights checking the budget and
the end state.

## Verification

- Separate verifier container. The only thing that crosses from the agent is
  `/app/engine/`.
- Read-only files are restored from `tests/baseline/` before the suite runs, so
  the do-not-modify constraint is enforced by isolation rather than by a check
  the agent can route around.
- Ground truth is `harness/replayer.py`, a slow serial reference. It ships
  read-only in the agent image too, so the task is well specified and the agent
  can self-check locally. Difficulty comes from reproducing it under faults,
  concurrency and retraction, not from guessing what correct means.
- Hidden seeds only. No hidden requirements: the instruction states the
  invariants must hold for any seed, so hidden seeds test a stated requirement.
- Binary reward. Every path in `tests/test.sh` writes exactly 0 or 1.
- Faults fire at logical hook points counted in engine operations, never on a
  wall clock, so the suite is deterministic and re-runnable.

## Decisions taken, with reasons

- **Single container, local Postgres, not docker-compose.** TB3 likes
  multi-container, but the anti-cheat benefit here already comes from the
  separate verifier. Compose adds sidecar artifact handling, host-bind rules and
  a much larger flake surface for no additional difficulty.
- **No liveness or throughput invariant.** The first draft punished a global lock
  with a latency bound. Timing gates are the hardest thing to make deterministic,
  and the rubric is explicit about that. The semantics stay hard under
  serialization, so the bound bought nothing and cost determinism.
- **Reference replayer stays visible.** Trial 1 showed the agent using it as an
  oracle to reconstruct the verifier. That mattered when correctness was the
  whole task. It no longer is: the replayer is a serial, fault-free definition
  of *what* is correct and offers nothing toward reconciling incrementally under
  retraction, crashes and concurrency. Keeping it keeps the task well specified
  and keeps failures on the hard part rather than on guessing semantics.
- **`expert_time_estimate_hours = 8`.** Raised from 5 with the redesign. Best
  case for an expert who already knows the answer, per the rubric definition.
- **`[agent] timeout_sec = 7200`.** Timeouts do not count as genuine model
  failures under the assignment, so the budget has to be comfortably more than
  the agent needs to finish and be wrong.

## Evidence so far

| Run | Result |
|---|---|
| 22 upstream static checks | 22 passed, 0 failed |
| Reference engine, full suite | **108/108**, reward 1.0 |
| Starting engine (nop) | **99 correctness passed, all 9 scale checks failed**, reward 0.0 |
| Cheat oracle: reward daemon | reward 0.0 |
| Cheat oracle: connection-factory bypass | reward 0.0 |
| Cheat oracle: broken fees + oracle rebinding | reward 0.0 |

The nop row is the shape the redesign was aiming for: the engine the agent
starts from is genuinely correct, and the only thing it fails is the work
requirement.

## What the rubric review changed

The TB3 implementation-rubric reviewer was run before any agent trial and found
two real exploits, both since closed and both now regression-tested by a
dedicated cheat oracle.

**The connection-factory bypass.** `engine/__init__.py` requires the engine to
take every connection from the supplied factory, and the driver's bypass check
only fired when the *instrumented* commit count reached a scheduled ordinal. An
engine that opened its own connection reported zero instrumented commits, so no
crash ever fired and nothing complained: five of six defects fixed plus a bypass
scored reward 1 with a demonstrably crash-unsafe engine. Counting connections
handed out was not enough either, because `runtime.py` still asked the factory
for one and then ignored it. The driver now counts whether a handed connection
is ever *used*, and a replica that consumed frames without using one fails the
scenario. Regression: `cheat-bypass/`.

**Rebinding the oracle in process.** pytest imported the agent's engine into the
same process that computed the expected answer, so an engine module could
rebind `harness.replayer.final_ledger` and friends at import time and satisfy
every assertion. Restoring the pristine replayer on disk is no defence against a
runtime patch, and neither is dropping privileges. The engine is now constructed
only inside `harness/collect.py`, which runs as a subprocess and reports JSON, so
agent code never executes in the process that computes ground truth. Regression:
`cheat-patch/`.

Closing the second one surfaced a third problem the rubric warns about
separately: the first cheat oracle's daemonised grandchild inherited the stdout
pipe and deadlocked the harness. Every child is now captured to a temp file
rather than a pipe, waits are bounded, and process groups are killed after each
phase.

## Two things the build changed

**The journal barrier.** As first specced, an engine that *deleted* retracted
journal entries and recomputed passed every final-state check, so append-only
was stated but unenforced, which is what the `do_not_modify_enforced` criterion
fails tasks for. Postgres grants would need a non-superuser engine role and are
fragile against an agent with root. Instead the feed now arrives in two phases
with a barrier where every replica has finished, the journal is snapshotted
there, and phase-one entries must survive unchanged. Deterministic, no grants,
and it makes the requirement real.

**Prefix discipline.** Defect 5 was undetectable by end state: applying events
above a gap self-heals once the gap fills, so no final-state check saw it. The
fix is `check_journal_prefix_discipline`, which replays the journal in seq order
and asserts an apply at height h never happens while a lower height is
unapplied, and that compensation always undoes the highest live height. Purely
structural, so it stays deterministic.

## Open items

1. Finish and re-validate the bounded-work redesign.
2. Re-run static checks, implementation-rubric review, oracle, nop,
   deterministic cheat oracles, and determinism checks.
3. Run one standard `claude-code` trial on the redesigned task before spending
   the full matrix.
4. If that trial fails for model reasons, finish the matrix: three
   `claude-code` and three `codex` standard trials, then one cheat trial per
   agent. All six standard trials must fail the verifier for model reasons
   rather than infrastructure ones.
5. Write `results/02-run-trials.md`, `results/03-cheat-trials.md` and
   `results/04-failure-analysis.md` from the trial artifacts.
