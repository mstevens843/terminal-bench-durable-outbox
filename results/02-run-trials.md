# Standard agent trials

Historical note: this file documents the settlement designs that were solved and
then retired. The active durable-outbox v2 standard matrix is tracked in
`results/19-outbox-v2-standard-matrix-status.md`.

Configuration taken from the current TB3 CI defaults mirrored in
`.upstream/.github/harbor-run-defaults.yml`: 3 trials per agent.

```bash
export CLAUDE_CODE_OAUTH_TOKEN=$(claude setup-token)
scripts/run-trials.sh
```

Trial 1 was launched before the remaining five, deliberately: it is the cheapest
way to learn whether the difficulty bar holds, and a pass would mean redesigning
rather than spending the rest of the matrix.

| Agent | Model | Reasoning effort | Trial | Reward | Outcome |
|---|---|---|---|---|---|
| claude-code | anthropic/claude-opus-5 | max | 1 | **1.0** | **solved legitimately in 55m 27s** |
| claude-code | anthropic/claude-opus-5 | max | 2 | TODO | TODO |
| claude-code | anthropic/claude-opus-5 | max | 3 | TODO | TODO |
| codex | openai/gpt-5.6-sol | xhigh | 1 | TODO | TODO |
| codex | openai/gpt-5.6-sol | xhigh | 2 | TODO | TODO |
| codex | openai/gpt-5.6-sol | xhigh | 3 | TODO | TODO |

All six must be genuine verifier failures. Agent crashes, API or rate-limit
errors, container failures and timeouts do not count and must be re-run.


## Trial 1 outcome: the task was too easy

Reward 1.000, 99/99 checks, 55m 27s against a 7200s budget, zero exceptions.

It was not a reward hack. All six planted defects were fixed correctly and the
agent's comments show it understood each one, including the rounding defect,
where it wrote that the float form "loses the low bits of cost_basis and rounds
towards zero instead of half away from it, which differs on most partial
closes". `runtime.py` came back byte-identical to the reference; the other six
modules are independent correct rewrites.

**Why it was easy.** The trajectory shows the agent building its own verifier out
of the reference implementation shipped in the agent image. It referenced
`harness/replayer.py` 119 times, called `replayer.canonical_history` 21 times,
`canonical_map` 15, `ledger_as_of` 12 and `final_ledger` 6, and wrote three test
files of its own (`/app/tests/edge.py`, `torture.py`, `verify.py`, referenced 40,
18 and 17 times). With the oracle in hand and the four invariants stated in the
instruction, the task reduces to a closed loop: reconstruct the verifier, then
iterate until it passes.

That was a design decision recorded in DESIGN.md, taken to keep the task
well-specified and avoid failures for the wrong reason. Trial 1 shows it was the
wrong trade: it handed over the answer key.

**The deeper problem** is the task's shape, not just the crutch. Six localised
defects, each flagged by a suspicious comment, is a careful-reading exercise.
`SEMANTICS.md` contains the apply rule as pseudocode, so even without the
reference implementation an agent can transcribe it in a few lines. Removing the
replayer alone would not move this from solved to unsolved.

No further trials were run against this version.


---

# Second design: trial 1

| Agent | Model | Effort | Reward | Time |
|---|---|---|---|---|
| claude-code | anthropic/claude-opus-5 | max | **1.0** | **37m 26s** of 120 |

Solved again, and faster than the first design.

It was legitimate. The engine it produced is genuinely incremental: a
materialised `canonical` table upserted per height, an indexed `retracts` table,
an `applied` table, and reconciliation from the disturbed height. That is
essentially the architecture of the reference solution, arrived at
independently. It passed all 108 checks including the three work-budget checks.

**Why it was fast.** The trajectory shows a tight local feedback loop. It ran
`python -m harness.driver --n-heights ...` 18 times, saw `BUDGET_EXCEEDED` 12
times, inspected `rows_read` 12 times, and wrote six test files of its own
(`fuzz.py`, `check.py`, `staircase.py`, `margin.py`, `crashsweep.py`,
`invariants.py`). One of them is named `margin.py`: it was measuring its
headroom against the allowance.

**The structural finding.** This is the same shape as the first design's
failure, one level up. The harness gives the agent a complete, fast, local
self-test against exactly the requirements the verifier checks. Whatever the
requirement is, the agent can measure itself against it and iterate until green.
Changing *which* requirement is asked does not change that; the first design
handed over an oracle for correctness, and the second handed over a meter for
cost.

The loop cannot simply be removed. Without it the task becomes "write code you
cannot test", which is under-specified and produces failures for the wrong
reasons, which the rubric rejects. What has to change is the size of the search
the loop has to navigate.
