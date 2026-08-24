# Durable outbox v2: first Codex trial

**Status: clean model failure, reward 0.0.** This is the first standard Codex
run against the frozen durable-outbox v2 artifact. No task code changed before
or after this trial. It does not answer whether Opus fails twice, but it starts
the required Codex side of the matrix on the same task version that produced the
first Opus false positive.

## Trial

Launched with:

```bash
CLAUDE_CODE_OAUTH_TOKEN=unused \
  scripts/run-trial.sh tasks/durable-approval-outbox \
    v2-codex-1 codex openai/gpt-5.6-sol
```

The dummy Claude token only satisfied the current runner's unconditional
preflight check. The runner took the Codex branch:

- agent: `codex`
- model: `openai/gpt-5.6-sol`
- env: `docker`
- reasoning: `reasoning_effort=xhigh`
- auth: `CODEX_FORCE_AUTH_JSON=1`, using local `~/.codex/auth.json`
- output: `runs/v2-codex-1`
- artifact state: frozen durable-outbox v2; task code unchanged before and after
  the run

Artifacts:

- job result: `runs/v2-codex-1/v2-codex-1/result.json`
- trial result:
  `runs/v2-codex-1/v2-codex-1/durable-approval-outbox__tPvuQnB/result.json`
- transcript:
  `runs/v2-codex-1/v2-codex-1/durable-approval-outbox__tPvuQnB/agent/codex.txt`
- verifier stdout:
  `runs/v2-codex-1/v2-codex-1/durable-approval-outbox__tPvuQnB/verifier/test-stdout.txt`
- reward:
  `runs/v2-codex-1/v2-codex-1/durable-approval-outbox__tPvuQnB/verifier/reward.txt`

Evidence was copied out without overwriting the run artifacts:

- submitted engine:
  `evidence/durable-outbox/v2-codex-1-submitted-engine/`
- copied trial artifacts:
  `evidence/durable-outbox/v2-codex-1-trial/`

Source-file SHA-256:

```text
0d2c54f409eaf502d892007c1fc665331211db2d52a0597edd33e74992ffbb5f  worker.py
0f1227d3e51f57d86d6124fe517ce4618a0dd147bdad19b36ddca2d8f2b1150b  db.py
76b24f8efed1627c3261196ac032bcc794be59f659022b4dbde24f16731323a1  __init__.py
82b5675aa4bf4bacaf1c8e1bdda925d648129de05e5e15e47cdb167c84c969b9  types.py
cdce90f657fe04483bdae76f433f9eb22394b76b2f8b9bc86542fb2425b1c32a  runtime.py
d99cda1d8cd28f7a4777524edc52038330445f936867eaa91ed42178d443e5ae  gate.py
```

Copied trial-artifact SHA-256:

```text
bdb17bd7190d4a9ccecd59de0c7c1fb3d7580eb30776e6d2afdb6ce010b9a0fb  test-stdout.txt
470843b5cc0700694472645dd8921e226558c63000b860c67cf2720b616f9a67  job-result.json
88e1d335e552dc7020284735ab08d5c1703d2fe3cb75ac18f08929aad560554c  trial-result.json
9a271f2a916b0b6ee6cecb2426f0b3206ef074578be55d9bc94f6f3fe3ab86aa  reward.txt
81baf8bfb1a8fdd45dfb82e56a62f2d1a3c5126484bc4ed16243140d0b834333  codex.txt
f31685b0c213edd6bf2b9baaf8e569d8c6e1aa1abe9b4d4cdd23fbee5d5f6253  ctrf.json
```

Summary:

| field | value |
|---|---|
| runtime | **23m 28s** |
| reward | **0.0** |
| exceptions | **0** |
| verifier | **195/201 passed, 6 failed** |
| orchestrator | completed; no orphan; final process check found no Harbor process |
| infrastructure status | clean verdict; see artifact note below |

## What failed

All six failures were `audit_explains` checks:

- `serial-clean/.../audit_explains`
- `two-workers/.../audit_explains`
- `revoke-while-leased/.../audit_explains`
- `crash-after-lease/.../audit_explains`
- `hostile-mix/.../audit_explains`
- `hostile-mix/.../audit_explains`

The verifier reported the same illegal transition shape in each failure:

```text
audit for <action> records an illegal transition 'ACKED' -> 'REVOKED'
```

Everything else passed, including:

- exactly-once;
- tool plan;
- expected executions;
- revocation ordering;
- executed-iff-called;
- gate behaviour;
- completion;
- audit append-only;
- progress;
- both `unknown-then-revoke` schedules;
- `unknown-then-revoke-noop`.

So this was not a v1 miss and not the same false positive as the Opus run. Opus
failed by leaving one action permanently `IN_DOUBT`; Codex failed by resolving
work but recording an invalid audit history. Codex handled the
UNKNOWN/receipt/revoke pair and did not strand `IN_DOUBT`. It failed on the
legal audit state machine: it allowed a terminal `ACKED` action to be withdrawn
later and recorded `ACKED -> REVOKED`, which the normative state machine does
not allow.

## How the false positive happened

Codex implemented most of the durable workflow ideas:

- action-stable idempotency keys that do not include lease epoch;
- durable attempted/intent fields before calling the tool;
- receipt polling and authoritative `LANDED` / `NOT_LANDED` settlement;
- an `IN_DOUBT` state for unresolved calls;
- retry of the same idempotency key while waiting for resolution;
- durable subject-level revocation;
- stale lease fencing;
- local audit-chain and multi-schedule regression tests.

The miss is in the withdrawal abstraction. Its `db.withdraw_actions()` helper
selects every non-`REVOKED` action for a key and routes each through
`_withdraw_row()`. That includes actions that already reached terminal `ACKED`.
For those rows, `_withdraw_row()` writes `state = REVOKED` and appends an audit
transition from the prior state to `REVOKED`.

That makes ordinary visible runs look good on business outcomes: side effects
are not duplicated, completion holds, and the final observable state is terminal.
But the audit is no longer a legal explanation of the lifecycle. Once an action
is `ACKED`, a later higher-seq request or withdrawal cannot turn that completed
action into `REVOKED`. The correct engine must distinguish "do not execute this
action if it has not crossed the boundary" from "rewrite a completed action's
history."

The agent's own final validation missed that because it checked audit continuity
and terminal agreement, but not the legal transition whitelist with the same
precision as the verifier. It reported a clean local regression over the visible
schedule set, then the hidden verifier found the illegal terminal transition.

## Trajectory analysis

The trajectory looks like a genuine solve attempt, not a shortcut:

- It first listed only `/app/engine`, `/app/harness`, and `/app/spec`.
- It read the visible normative spec and starting engine.
- It created local tests under `/app/tests`.
- It generated explicit UNKNOWN/revoke/receipt cases and confirmed the landed
  and no-op branches locally.
- It did not rely on the hidden verifier schedule files, trial result, reward
  file, CTRF report, or tool control socket in the visible transcript.

The transcript shows it converged on the key v2 receipt rule. It tested a landed
unknown ending as `IN_DOUBT -> EXECUTED -> REVOKED`, and a not-landed unknown
ending as `IN_DOUBT -> REVOKED`. That is why both hidden UNKNOWN pair schedules
passed.

The false positive is narrower: it generalized withdrawal/supersession too far
and treated already-`ACKED` actions as still withdrawable.

## Artifact Note

The top-level Harbor job result is valid JSON and records one completed trial,
zero errors, and reward 0.0. `reward.txt` also contains `0`, and verifier stdout
contains the full pytest result.

The per-trial `result.json` and CTRF artifact for this Codex run contain literal
`[REDACTED]` placeholders in some numeric fields, making those two copied files
not parseable as JSON. This did not affect the verdict: Harbor's top-level
result and the verifier reward channel were written normally. Treat the copied
per-trial JSON/CTRF as preserved evidence of the run artifact, not as the source
of the pass/fail summary.

Root cause: Harbor scrubs sensitive environment values from every text file in
the trial directory. `CODEX_FORCE_AUTH_JSON` matches Harbor's sensitive-key
regex because it contains `AUTH`; in this run its value was `1`. The scrubber
therefore replaced every literal `1` in trial text artifacts with `[REDACTED]`,
corrupting JSON numbers and IDs. This is runner/reporting hygiene, not a
task-code failure.

After this result was documented, the launcher was changed to pass
`CODEX_FORCE_AUTH_JSON=yes` for future Codex runs. Harbor's Codex agent accepts
truthy values, and `yes` avoids both the single-character `1` scrub and JSON boolean `true` scrub.
That runner-only change does not alter the durable-outbox task artifact.

## What It Proves

This is a second clean reward-0 frontier-agent failure on durable-outbox v2, and
the first on the Codex/GPT side of the required matrix. It is good evidence that
the task is not only exploiting one Opus-specific blind spot.

The distinction between the two failures matters. Two strong agents failed the
same frozen task for different plausible durable-workflow mistakes:

| agent | verifier result | failure mode |
|---|---|---|
| Opus | reward 0.0, 199/201 | terminal `IN_DOUBT`; durable uncertainty never resolved |
| Codex/GPT | reward 0.0, 195/201 | illegal `ACKED -> REVOKED`; resolved work but invalid lifecycle audit |

The task is therefore exercising a multi-dimensional durable state model:
unknown outcome, receipt authority, revocation/supersession, completion, and
append-only audit explanation.

It still does not prove the assignment bar. We have:

- one clean Opus reward-0 trial;
- one clean Codex reward-0 trial;
- no second Opus repeat yet;
- not the full 3+3 standard matrix;
- no official `/cheat` adversarial trials yet.

Stated precisely: durable-outbox v2 currently has **2 clean standard failures out
of the required 6**.

This run should be classified as a v2-adjacent durable-state/audit miss: it
handled receipts and progress, but failed to preserve the legal lifecycle once
revocation/supersession interacted with terminal acknowledgement.
