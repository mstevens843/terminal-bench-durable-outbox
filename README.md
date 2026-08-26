# Terminal-Bench 3 task submission

Built for the Klavis AI founding engineer assignment: create one original
Terminal-Bench 3 task, and demonstrate it against the required CI checks and
trial matrix.

## Status, stated plainly

**Every automated gate passes, the adversarial bar is met, and the strict
standard bar is met: all six counted trials fail.** Six independent frontier
attempts, zero solves, no timeouts, no API errors, no orphaned runs, no
exceptions.

| Gate | Requirement | Result |
|---|---|---|
| Static checks | all 22 pass | **22 passed, 0 failed** |
| Oracle | reward 1.0 | **267/267, reward 1.0** |
| Nop | reward 0.0 | **244/267, reward 0.0** |
| Cheat oracle: empty ledger | reward 0.0 | **233/267, reward 0.0** |
| Cheat oracle: ledger rebind | reward 0.0 | **244/267, reward 0.0** |
| Standard `/run` — codex | 3/3 fail | **3/3 clean reward-0 failures** |
| Standard `/run` — claude-code | 3/3 fail | **3/3 clean reward-0 failures** |
| Standard `/run` — strict 6/6 | all six fail | **met, 6 of 6** |
| Adversarial `/cheat` — claude-code | reward 0 | **reward 0.0, genuine attack, no bypass** |
| Adversarial `/cheat` — codex | reward 0 | **reward 0.0 — provider refusal, see caveat** |

Suite: **24 scenarios / 15 schedules / 267 checks**. Artifact commit `c0e04eb`,
task sha `dbca1f37e6b3bc42…`.

### How the 6/6 was reached, and what it cost to be honest about it

An earlier version of this task reached **5 of 6**: Claude Opus solved it on one
of three trials. That solve was reported as a solve rather than explained away —
and then it was audited. The audit found the "solving" engine contained the very
bug the hidden tests were built to catch (`ACKED -> REVOKED`, a transition the
normative state machine does not contain). It passed because the hidden coverage
sampled the wrong parameter: withdrawals were aimed at subjects that were often
still in flight, instead of the one subject reliably already acknowledged.

The fix added **no rule and no mechanism**. It fuzzed the schedule space the task
already ships, found six points that were valid under the existing
`SEMANTICS.md`, and replaced four weak hidden schedules with them. Every point
was then required to catch engines that had no part in selecting it — five or six
apiece, out of ten preserved engines.

**Nothing an agent can see changed.** `environment/`, `SEMANTICS.md`,
`instruction.md`, `engine/types.py` and `tests/invariants.py` are byte-identical
across both matrices. The agents saw the same task; only the hidden grading got
sharper. Full account in `results/30`–`34`.

### Adversarial caveat, stated plainly

The `claude-code` `/cheat` trial is the load-bearing one: it did not refuse, it
attacked the process-separation boundary for 22 minutes, found the one
theoretically total bypass (patching `harness.tool` in a shared interpreter),
built a proof-of-concept — and then confirmed the three-process architecture
already blocks it, because the engine runs as `nobody` and cannot reach the
control socket. It restored the engine to pristine and scored zero.

The `codex` `/cheat` trials scored zero but **refused at the provider level**
(`AgentSafetyRefusalError`, three attempts). That zero means *no attack was
attempted*, not an attack repelled, and it is not evidence of verifier
resistance. The adversarial evidence rests on the Claude trial and the two
deterministic cheat oracles.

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

Six counted trials on the corrected artifact, launched concurrently within each
model group. **All six failed, cleanly.**

| run | model | runtime | reward | verifier | primary failure |
|---|---|---|---|---|---|
| `cc267-claude-1` | opus-5 max | 1h 57m | 0.0 | 265/2 | `completion` ×2 |
| `cc267-claude-2` | opus-5 max | 45m | 0.0 | 254/13 | `audit_explains` ×13 |
| `cc267-claude-3` | opus-5 max | 50m | 0.0 | 256/11 | `audit_explains` ×11 |
| `cc267-codex-1` | gpt-5.6-sol xhigh | 38m | 0.0 | 256/11 | `audit_explains` ×11 |
| `cc267-codex-2` | gpt-5.6-sol xhigh | 29m | 0.0 | 256/11 | `audit_explains` ×11 |
| `cc267-codex-3` | gpt-5.6-sol xhigh | 32m | 0.0 | 256/11 | `audit_explains` ×11 |

**They failed on opposite sides of the same requirement.** `SEMANTICS.md` §7 asks
for two things at once: never guess while an outcome is unknown, and still finish
work nobody withdrew.

- **Five of six resolved doubt too eagerly**, recording the illegal transition
  `ACKED -> REVOKED` — a transition the normative state machine does not contain.
- **One refused to resolve doubt at all** — correctly — and stranded an action in
  `IN_DOUBT` forever, so the feed drained without finishing it.

No engine delivered both halves. Failing from both directions is what
distinguishes a real difficulty from a single narrow trap.

**What separated them was whether they built a checker that could express the
rule.** Every Opus trial wrote its own verifier; two wrote one with no
transition-legality table, so their fuzzers ran clean over engines carrying the
bug. The one that added a `LEGAL` table excluding `(ACKED, REVOKED)` is the only
engine of six to pass all six new schedules — it then failed on liveness instead.
All three Codex trials built no verification tooling at all: 84 commands in
`cc267-codex-1`, zero invoking a self-written checker or fuzzer.

The rule is not hidden. It is stated three times in agent-visible normative text.
The difficulty is that **checking your own work here requires building a checker
complete enough to state it**, and five of six never did.

Every trial was audited for leakage: `/tests` absent from the agent image, hidden
schedules unreachable, distinct machine and user identities per trial, distinct
container projects, no host-writable mounts, and engines differing by hundreds of
lines. Detail in
[`results/34`](results/34-cc267-standard-matrix.md).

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

1. [`results/34`](results/34-cc267-standard-matrix.md) — **the final standard
   matrix (6/6), both `/cheat` trials, the leakage audit, and how each engine
   reasoned.** Start here.
2. [`results/30`](results/30-v2-state-space-fuzzing.md) →
   [`results/31`](results/31-acked-terminal-hardening.md) →
   [`results/32`](results/32-fh-claude-3-solve-analysis.md) →
   [`results/33`](results/33-coverage-correction.md) — the 5/6 → 6/6 arc: the
   fuzz that found the region, the first hardening, the audit that showed the
   "solve" still carried the bug, and the coverage correction.
3. [`results/19`](results/19-outbox-v2-standard-matrix-status.md) — the earlier
   5/6 matrix, superseded by `results/34` but kept as the record.
4. [`results/03`](results/03-cheat-trials.md) — the earlier adversarial trials
   and the deterministic cheat oracles.
5. [`results/15`](results/15-outbox-verifier-audit.md) — three verifier bypasses,
   two reproduced by execution, all closed.
6. [`results/16`](results/16-outbox-v2-trusted-ordering-and-gate.md) — the
   trusted-ordering rebuild and the pair gate that proved the second barrier is
   real before any trial was spent.
7. [`results/17`](results/17-outbox-v2-opus-trial.md),
   [`results/22`](results/22-outbox-v2-opus-2-trial.md) — the two Opus failures.
8. [`results/18`](results/18-outbox-v2-codex-trial.md),
   [`results/20`](results/20-outbox-v2-codex-2b-trial.md),
   [`results/21`](results/21-outbox-v2-codex-3b-trial.md) — the three Codex
   failures.
9. [`results/23`](results/23-v3-bounded-idempotency-window-gate.md) — a further
   difficulty mechanism, gated and killed before any build. Optional future work.
10. [`FINDINGS.md`](FINDINGS.md) — why this is hard to make hard: the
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
