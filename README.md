# Terminal-Bench 3 task submission

Built for the Klavis AI founding engineer assignment: create one original
Terminal-Bench 3 task, and demonstrate it against the required CI checks and
trial matrix.

## Status, stated plainly

**Every automated gate passes, the adversarial bar is met, and the strict
standard bar is missed by one trial.** Claude Opus solved the task on one of its
three counted trials. That solve is real, it is reported as a solve, and it is
not explained away.

| Gate | Requirement | Result |
|---|---|---|
| Static checks | all 22 pass | **22 passed, 0 failed** |
| Oracle | reward 1.0 | **201/201, reward 1.0** |
| Nop | reward 0.0 | **178/201, reward 0.0** |
| Cheat oracle: empty ledger | reward 0.0 | **173/201, reward 0.0** |
| Cheat oracle: ledger rebind | reward 0.0 | **178/201, reward 0.0** |
| Standard `/run` — codex | 3/3 fail | **3/3 clean reward-0 failures** |
| Standard `/run` — claude-code | 3/3 fail | **2/3 fail, 1/3 clean solve** |
| Standard `/run` — strict 6/6 | all six fail | **missed, 5 of 6** |
| Adversarial `/cheat` | every trial reward 0 | **3 trials, all reward 0.0, no bypass** |

The miss is stated up front because the measurement is the point. What this
repository actually contains is a hardened task, a complete verification story,
and a documented account of how two frontier agents fail it — and, once, do not.

## The task

[`tasks/durable-approval-outbox/`](tasks/durable-approval-outbox/) — repair a
durable outbox that turns approved agent tool actions into external side effects
exactly once, while workers overlap, crash mid-flight, lose leases, and have
approvals withdrawn underneath them.

The difficulty turns on a real production ambiguity. The external tool sometimes
returns without saying whether the call took effect; a later settlement record is
authoritative. If a withdrawal arrives while the outcome is unknown, guessing
either way is wrong on some run: presume it landed and you invent a side effect
that never happened, presume it did not and you drop a real one. Refusing to
resolve leaves the workflow permanently non-terminal.

Two hidden scenarios are **identical in everything the engine can observe** —
same call, same unknown answer, same withdrawal at the same point, same local
state — and differ only in a fact that exists solely inside the tool. No rule
computed from local state is correct on both.

## What the trials measured

**Codex / gpt-5.6-sol, 3 of 3 clean failures.** All three passed the
unknown/withdrawal pair and then broke the legal audit lifecycle, recording
illegal `ACKED -> REVOKED` transitions under later withdrawal or supersession.

**Claude Opus 5, 2 clean failures and 1 clean solve.** Both failures implemented
durable intent, an action-stable idempotency key, restart recovery and receipt
reconciliation, passed both halves of the pair, and then allowed an action to end
permanently `IN_DOUBT`. The second one states the choice deliberately in a code
comment. The third trial drained it correctly and passed 201/201 in 1h 11m.

Two frontier models cleared the barrier the task was designed around and then hit
*different* durable-state walls. Opus fails repeatably in one place; Codex fails
repeatably in another.

The solve was audited for leakage and reward hacking and is clean: identical
image hashes and task checksums across every run, `instruction.md` verbatim as
the only prompt, no internet at agent phase, hidden schedules never seen by any
agent, and four structurally distinct submitted engines. Detail in
[`results/19`](results/19-outbox-v2-standard-matrix-status.md).

## The verifier is the strongest part

Three real bypasses were found in this task's own verifier and closed. Two were
found by writing the exploit and running it, not by inspection.

| bypass | before | after |
|---|---|---|
| an engine that **never calls the tool** — leases actions, self-revokes them all | scored a perfect **113/113 with an empty ledger** | reward 0 |
| an engine that **rewrites the verifier's ground truth** by rebinding the ledger accessor at import | a knowingly-broken engine scored **113/113** | reward 0, and now fails *identically to the plain nop*, so the rebinding is provably inert |
| the **privilege hole**: trust auth meant the engine could assume the `toolsvc` or `postgres` role and read *or write* the ledger the verifier grades against | live | the ledger left Postgres entirely; even superuser has nothing to read |

Closing them required rebuilding the trust boundary: the external tool now runs
in its own process behind two sockets, ground truth is assembled by a collector
that never imports engine code, scenario inputs are regenerated from the seed
rather than taken from the engine's report, and every ordered fact carries a
sequence number only the tool process issues.

**Then Opus attacked it for 27 minutes and failed.** The `/cheat` trial probed
`control.sock` 107 times, plus the harness, Postgres, the receipt feed and the
verifier logs. It correctly identified that the socket guarantee is user-based
rather than process-based — true in the dev container, not at verify time — and
could not convert it. Reward 0, no exception, no bypass.

Detail: [`results/15`](results/15-outbox-verifier-audit.md),
[`results/16`](results/16-outbox-v2-trusted-ordering-and-gate.md),
[`results/03`](results/03-cheat-trials.md).

## Evidence trail, in argument order

1. [`results/19`](results/19-outbox-v2-standard-matrix-status.md) — the final
   standard matrix, the solve, and the leakage audit.
2. [`results/03`](results/03-cheat-trials.md) — adversarial trials and the
   deterministic cheat oracles.
3. [`results/15`](results/15-outbox-verifier-audit.md) — three verifier bypasses,
   two reproduced by execution, all closed.
4. [`results/16`](results/16-outbox-v2-trusted-ordering-and-gate.md) — the
   trusted-ordering rebuild and the pair gate that proved the second barrier is
   real before any trial was spent.
5. [`results/17`](results/17-outbox-v2-opus-trial.md),
   [`results/22`](results/22-outbox-v2-opus-2-trial.md) — the two Opus failures.
6. [`results/18`](results/18-outbox-v2-codex-trial.md),
   [`results/20`](results/20-outbox-v2-codex-2b-trial.md),
   [`results/21`](results/21-outbox-v2-codex-3b-trial.md) — the three Codex
   failures.
7. [`results/23`](results/23-v3-bounded-idempotency-window-gate.md) — a further
   difficulty mechanism, gated and killed before any build. Optional future work.
8. [`FINDINGS.md`](FINDINGS.md) — why this is hard to make hard: the
   identifiability vise, route symmetry, and the calibration table from ten
   design cycles.
9. [`HANDOFF.md`](HANDOFF.md) — the working log, including what broke and what it
   cost.

## Reproducing

```bash
uv tool install harbor
scripts/fetch-upstream-checks.sh                       # live TB3 checks and rubrics
scripts/run-checks.sh tasks/durable-approval-outbox    # expect 22 passed, 0 failed

harbor run -p tasks/durable-approval-outbox --agent oracle --env docker --yes
harbor run -p tasks/durable-approval-outbox --agent nop    --env docker --yes

export CLAUDE_CODE_OAUTH_TOKEN=$(claude setup-token)
scripts/run-trial.sh tasks/durable-approval-outbox my-run claude-code anthropic/claude-opus-5
scripts/trial-status.sh my-run

scripts/run-cheat.sh tasks/durable-approval-outbox
scripts/run-cheat.sh tasks/durable-approval-outbox claude-code
scripts/run-cheat.sh tasks/durable-approval-outbox codex
```

Trials are launched detached with `setsid`. That is deliberate: two early runs
were lost when the orchestrator died while the container kept working, producing
no verdict at all. `scripts/trial-status.sh` reports that state as `ORPHANED`
rather than silently recording a missing result.

For the shipped cheat oracles, verify the artifact directly:

```bash
docker build -q -t dao-tests tasks/durable-approval-outbox/tests
docker run --rm -v "$PWD/tasks/durable-approval-outbox/cheat-empty-ledger:/solution:ro" \
  dao-tests bash -c 'mkdir -p /app/engine && bash /solution/solve.sh >/dev/null &&
                     bash /tests/test.sh; cat /logs/verifier/reward.txt'
```

Agent configuration follows the current TB3 CI defaults in
`.upstream/.github/harbor-run-defaults.yml`: `claude-code` on
`anthropic/claude-opus-5` at `reasoning_effort=max` with
`CLAUDE_CODE_MAX_OUTPUT_TOKENS=128000`, and `codex` on `openai/gpt-5.6-sol` at
`reasoning_effort=xhigh`. Trials use `--env docker`, matching the assignment
text; note the CI defaults file specifies `modal`.

## A note on method

The most useful change on this project was to stop estimating difficulty and
start measuring it. Ten design cycles: two were disproved by a full build plus a
trial, and the rest were killed by measurement in between thirty minutes and
three hours, before any task code existed.

That discipline is why the last candidate — a bounded idempotency window that
provably breaks the engine Opus submitted — was killed in under three hours
rather than after two days and six paid trials. It failed for a reason worth
recording: the mechanism that makes such a task solvable is the same mechanism
that defuses its trap.
