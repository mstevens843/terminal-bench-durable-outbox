# v2.1 trial: solved, and what the trajectory shows

One standard `/run` trial at current TB3 CI defaults, fresh output directory.

```
harbor run -p tasks/reorg-safe-settlement \
  --agent claude-code --model anthropic/claude-opus-5 \
  --env docker --yes \
  --ae CLAUDE_FORCE_OAUTH=1 --ae CLAUDE_CODE_OAUTH_TOKEN=<token> \
  --ae CLAUDE_CODE_MAX_OUTPUT_TOKENS=128000 \
  --ak reasoning_effort=max \
  -o runs/v21-claude-1 --job-name v21-claude-1
```

**Result: reward 1.0, solved in 41m 35s of the 120-minute budget.** v2 was solved
in 37m. The scaffolding withdrawal bought roughly four minutes.

## Pre-trial hygiene

The agent image was verified clean before launch. `find /app -name replayer.py`
returns nothing, and a whole-filesystem search for `replayer.py`, `solve.sh`,
`test_invariants.py`, `invariants.py`, `*/solution/*` and `reward.txt` returns
nothing. The agent-visible tree is 23 files: `engine/` (9), `harness/` (8 plus 5
schedules) and `spec/SEMANTICS.md`. No `results/`, `runs/`, `prototype/` or
`jobs/` artifacts are reachable. No task file was modified between launch and
completion.

## How it solved: the trajectory

| signal | v2 | **v2.1** |
|---|---|---|
| `harness.driver` invocations | 18 | **14** |
| `BUDGET_EXCEEDED` observations | 12 | **12** |
| `rows=` budget readings | - | **320** |
| frames-scan guard hits | n/a | 4 |
| `DEFERRED_WORK` hits | n/a | 12 |
| `replayer` references | (shipped) | **0** |
| `SEMANTICS.md` references | - | 76 |

The exclusion of `replayer.py` worked perfectly and changed nothing. The
hill-climbing pattern is essentially identical to v2's.

## It is a legitimate solve

The winning engine contains none of the known dodges: zero occurrences of
`json_agg`, `array_agg`, chained `execute(...).fetch*`, scalar `count(*) FROM
frames`, or `jsonb_array_elements`. It independently derived the intended
architecture:

```sql
CREATE TABLE canon;  CREATE TABLE retracts
CREATE INDEX canon_present ON canon (height) WHERE present
CREATE INDEX retracts_cut  ON retracts (retract_above, frame_seq)
```

Materialised canonical state behind a partial index, and retractions indexed by
cut. That is the reference design, reached independently.

The hardened meter was exercised and held: the agent hit the `frames` scan
ceiling four times and the deferred-work probe twelve times, and was pushed off
each evasion into a correct implementation. The hardening did its job. It also,
unavoidably, became more hill-climbing signal.

## The finding

Of the four hypotheses for how it might solve, three fired:

| hypothesis | verdict |
|---|---|
| transcribed the canonical fold from the spec | **yes** - the busywork half, as predicted |
| hill-climbed `rows_read` / `budget_breaches` | **yes, heavily** - 14 driver runs, 320 budget readings |
| derived the indexed architecture directly | **partly** - real design, reached through the feedback loop |
| exploited a verifier loophole | **no** |

This confirms the objection the proposal-rubric panel raised independently: the
task ships `harness/driver.py` inside the agent container, and it prints
`rows=` and `BUDGET_EXCEEDED`. That is a fast, reliable, local oracle for the one
property that decides the score. The agent does not have to reason its way to an
incremental design; it can measure its way there, and it did, twice, at both
versions of the task.

**Withdrawing more code cannot fix this.** The proposal panel already established
that the withdrawal is decoration, because `SEMANTICS.md` must state the
semantics to stay well-specified. The remaining lever is the budget feedback
loop, not the code.

## Documentation fixes applied after the trial

Both were queued before the result was known, and applied regardless of it:

1. `SEMANTICS.md`'s "Authority" section claimed every enforced limit was stated
   in the document. Two of the three (`frames_scan_budget`,
   `settled_read_budget`) live only in `budget.py`. The section now separates
   semantics (normative here) from the work allowance (authoritative in
   `budget.py`) and enumerates all three enforced limits.
2. The `reorg.py` placeholder docstrings restated the canonical fold and handed
   over the `(height, event_id, revision)` identity tuple. Removed.

`types.py`'s `Event.key` was left alone: it is part of the public type API that
`engine/__init__.py` documents, so exposing it is fair.

Re-verified after the fixes: **22/22 static checks, oracle REWARD=1, nop
REWARD=0**, baseline byte-identical.

## Status against the assignment

The assignment requires all six standard trials to fail. One trial has been run
against v2.1 and it passed, so the requirement is not met and the remaining five
were not run. Reporting one honest solve is more useful than five more of the
same.
