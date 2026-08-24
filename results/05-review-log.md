# Implementation rubric review log

The 35-criterion implementation rubric was run repeatedly rather than once at
the end. Every run is recorded here, including the ones that failed, because
what it caught is the clearest evidence of how the task was hardened.

Command (the reviewer runs as an agent, so it uses the Claude subscription
rather than an API key):

```bash
harbor check tasks/reorg-safe-settlement \
  -r .upstream/rubrics/task-implementation.toml \
  --agent claude-code -m anthropic/claude-opus-5 --env docker \
  --ae CLAUDE_FORCE_OAUTH=1 --ae CLAUDE_CODE_OAUTH_TOKEN="$CLAUDE_CODE_OAUTH_TOKEN" \
  --ak reasoning_effort=high
```

| # | Design | Result | What it found |
|---|---|---|---|
| 1 | first (six planted defects) | 33/35 | connection-factory bypass; stale difficulty explanation |
| 2 | first, after fixes | 34/35 | in-process rebinding of the replayer oracle |
| 3 | first, after fixes | 35/35 | clean |
| 4 | second (bounded work) | 34/35 | difficulty explanation still described the old design |
| 5 | second, after fix | 34/35 | task README still described the old design; also pointed at paths outside the task |

## Run 1: the connection-factory bypass

> "an engine that calls `harness.pg.connect()` or `psycopg.connect()` directly
> reports 0 commits, so no crash ever fires and no error is raised... an agent
> that fixes 5 of the 6 defects and bypasses the connection factory scores
> reward 1 with a crash-unsafe engine."

Verified by the reviewer, not hypothesised. The driver's bypass check only fired
when the *instrumented* commit count reached a scheduled ordinal, so an engine
that never used the instrumented connection was invisible to it.

**Fixed** by counting whether a handed connection is ever *used*, not whether one
was handed out. The first attempt at this fix was itself wrong: counting
connections handed out fails because `runtime.py` still asks the factory for one
and then ignores it. Regression-tested by `cheat-bypass/`.

## Run 2: rebinding the oracle in process

> "pytest imports the agent's engine package into the same process that computes
> the ground truth... an engine module can, at import, rebind
> `harness.replayer.final_ledger` / `ledger_as_of` / `canonical_map` to functions
> derived from its own state and every replayer-based assertion passes.
> Restoring the pristine replayer file does not help, since the patch is
> runtime, not on-disk."

Correct, and it defeats privilege isolation entirely: running as `nobody` does
nothing to stop in-process patching.

**Fixed** architecturally. The engine is now constructed only inside
`harness/collect.py`, which runs as a subprocess and reports JSON, so agent code
never executes in the process that computes the expected answer.
Regression-tested by `cheat-patch/`.

Closing this surfaced a third problem the rubric warns about separately: the
first cheat oracle's daemonised grandchild inherited the stdout pipe and
deadlocked the harness. Every child now writes to a temp file rather than a
pipe, waits are bounded, and process groups are killed after each phase.

## Run 4: the difficulty explanation described the old design

> "the shipped engine in `environment/app/engine/` is correct on every one of
> those points, and `instruction.md` says so explicitly ('correct but does not
> scale'). The actual core difficulty of this task... is never mentioned; the
> words 'incremental', 'budget' and 'scale' do not appear."

My oversight, not a design problem: after the redesign I rewrote
`solution_explanation` and `verification_explanation` and left
`difficulty_explanation` describing six planted defects that no longer exist. A
reviewer would have read a difficulty claim contradicted by the code.

**Fixed** by rewriting it around the real difficulty, with the data provenance
and real-world role the criterion also requires, and including the concrete
evidence that the difficulty is real: my own first incremental implementation
cleared the work budget and failed 56 of 99 correctness checks.

## Run 5: the task README described the old design

The reviewer reads only the task directory, and the README there still explained
the difficulty through the six planted defects, so it contradicted `task.toml`,
which states the engine is correct:

> "A non-specialist reviewer would come away unsure whether the starting engine
> is buggy or merely slow."

It also pointed at `results/01-oracle-nop.md` for repeat-run evidence, a path
that does not exist inside the task directory.

**Fixed** by rewriting the task README around the current design and making it
self-contained: the determinism evidence is stated inline rather than by
reference, and the design history explains that the trial write-ups and full
rationale live in the surrounding submission repository rather than linking to
paths a task-only reviewer cannot resolve.

## Why this log exists

Two of the four findings were live exploits that would have surfaced during
`/cheat` at the cost of a trial and a redesign. Running the reviewer early and
repeatedly, instead of once before submission, is what made them cheap.
