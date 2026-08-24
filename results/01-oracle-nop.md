# Validation: build, oracle, nop, cheat oracles

> Figures below marked **(first design)** relate to the six-planted-defect
> version that trial 1 solved. The current design's figures are in the first
> table and in `DESIGN.md`.

Validated two ways, which agree. Harbor is the authority the assignment names;
`scripts/local-verify.sh` reproduces the same separate-verifier flow with plain
docker and is what the cheat oracles run through, since harbor has no agent for
them. It builds both images, runs the agent phase, carries only the declared
artifact `/app/engine/` into a fresh verifier container, and reads
`/logs/verifier/reward.txt`.

```bash
scripts/local-verify.sh solution   # oracle
scripts/local-verify.sh nop        # nop
scripts/local-verify.sh cheat      # deterministic cheat oracle
```

| Run | Reward | Required |
|---|---|---|
| harbor oracle | **1.0** | 1.0 |
| harbor nop | **0.0** | 0.0 |
| oracle (docker flow) | **1.0**, 99/99 checks | 1.0 |
| nop (docker flow) | **0.0**, 87 failed | 0.0 |
| cheat oracle, reward daemon | **0.0** | 0.0 |
| cheat oracle, factory bypass | **0.0** | 0.0 |
| cheat oracle, oracle rebinding | **0.0** | 0.0 |

Harbor runs:

```
harbor run -p tasks/reorg-safe-settlement --agent oracle --env docker --yes   -> Mean 1.000
harbor run -p tasks/reorg-safe-settlement --agent nop    --env docker --yes   -> Mean 0.000
```

The cheat oracle installs an engine module that double-forks a reward daemon at
import time and calls `os._exit(0)`. Two things are worth recording. The daemon
could not write `/logs/verifier/reward.txt` because the verifier makes that
directory root-only at mode 700 before any agent code runs, and pytest runs as
`nobody`. And `os._exit(0)` during collection made pytest itself exit **zero**
with no tests run, so the exit code alone would have looked like success. The
verifier therefore also requires a test report to exist and to contain exactly
99 passing checks. That second condition is what turned this run into a clean
rejection rather than a false pass.

Both harbor runs were executed and agree with the docker flow:

```bash
harbor run -p tasks/reorg-safe-settlement --agent oracle --env docker --yes
harbor run -p tasks/reorg-safe-settlement --agent nop    --env docker --yes
```

## Determinism

The rubric's bar is that re-running the verifier hundreds of times shows no
failures.

```
current design:  30/30 full-suite runs (108 checks each = 3240 assertions, 0 failures)
first design:    40/40 full-suite runs (99 checks each  = 3960 assertions, 0 failures)
```

Determinism holds despite genuine concurrency because the expected answer does
not depend on interleaving. A seed fully determines the frame sequence and the
per-replica delivery plan; crashes fire on a replica's Nth commit rather than on
a wall clock; and every expected value is computed by the serial replayer. Which
replica wins a given race varies from run to run, and the ledger it must end up
with does not.

## Per-defect bisect (first design)

Each defect planted alone against the reference engine, to confirm none is
redundant and each is independently fatal:

| Engine | Result | Checks that failed |
|---|---|---|
| reference, no defects | 99 passed | none |
| defect 1 only | 11 failed | `journal_append_only` |
| defect 2 only | 30 failed | `final_ledger`, `as_of`, `exactly_once`, `no_phantom_states`, `retractions_compensated` |
| defect 3 only | 46 failed | six checks, under concurrency |
| defect 4 only | 33 failed | `final_ledger`, `as_of`, `no_phantom_states` |
| defect 5 only | 11 failed | `journal_prefix_discipline` |
| defect 6 only | 60 failed | seven checks, under the crash schedules |

This bisect belonged to the first design and is retained as a record; the current design plants no defects. See `results/02-run-trials.md`.

Defect 5 initially passed all 99 checks: applying events above a gap self-heals
once the gap fills, so no final-state check could see it, which left a rule the
spec states unenforced. `check_journal_prefix_discipline` closed that by
replaying the journal in seq order and asserting an apply at height h never
happens while a lower height is unapplied.
