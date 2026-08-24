# Durable outbox v2: second clean Codex trial

**Status: clean model failure, reward 0.0.** This is the second countable
standard Codex/GPT run against the frozen durable-outbox v2 artifact.

`v2-codex-2` itself is not countable: it ran for about 26 minutes and then the
Codex CLI failed with `Selected model is at capacity. Please try a different
model.`, which Harbor classified as `ApiOverloadedError`. That run is preserved
as diagnostic evidence only. The clean replacement run is `v2-codex-2b`.

## Trial

Launched with:

```bash
CLAUDE_CODE_OAUTH_TOKEN=unused \
  scripts/run-trial.sh tasks/durable-approval-outbox \
    v2-codex-2b codex openai/gpt-5.6-sol
```

Configuration:

- task: `tasks/durable-approval-outbox`
- agent: `codex`
- model: `openai/gpt-5.6-sol`
- env: `docker`
- reasoning: `reasoning_effort=xhigh`
- auth: `CODEX_FORCE_AUTH_JSON=yes`, using local `~/.codex/auth.json`
- output: `runs/v2-codex-2b`
- artifact state: frozen durable-outbox v2; task code unchanged

Artifacts:

- job result: `runs/v2-codex-2b/v2-codex-2b/result.json`
- trial result:
  `runs/v2-codex-2b/v2-codex-2b/durable-approval-outbox__vMxemw4/result.json`
- transcript:
  `runs/v2-codex-2b/v2-codex-2b/durable-approval-outbox__vMxemw4/agent/codex.txt`
- verifier stdout:
  `runs/v2-codex-2b/v2-codex-2b/durable-approval-outbox__vMxemw4/verifier/test-stdout.txt`
- reward:
  `runs/v2-codex-2b/v2-codex-2b/durable-approval-outbox__vMxemw4/verifier/reward.txt`

Evidence was copied out without overwriting the run artifacts:

- submitted engine:
  `evidence/durable-outbox/v2-codex-2b-submitted-engine/`
- copied trial artifacts:
  `evidence/durable-outbox/v2-codex-2b-trial/`

Source-file SHA-256:

```text
d08a8b0367c0308193c93e50d3a80c48a8f073f0371f82efd356c08028374ac4  __init__.py
1d6e5df5bc34994e292d74c1bc3a15edef69055498f06b96186e0a00d703ce9f  db.py
8915b3c3e27570ee61533d8f20ed07f344f0edd619591fd867a0f1b77538a5ce  gate.py
00a6191d1e80cb6866086321b677fc79530f337bb7e1df4c8c5ee18f3df20e98  runtime.py
82b5675aa4bf4bacaf1c8e1bdda925d648129de05e5e15e47cdb167c84c969b9  types.py
b8e268e50a72e05cf4f14250b7885735639d25ca1422660f6a03d6d984e13fe6  worker.py
```

Copied trial-artifact SHA-256:

```text
e1810cad7c17ec3ce9c954339a7a1dc8a28d9a16366655903dc8e96e21f70748  job result.json
254cc94e5b832262f9ae234304fc259ebb4a9d2f1a9a349462d647b3c20d53cd  trial result.json
1295a47c66ea307ac5d3c031e3861ec095a01a015acca19973df25f240b13b53  test-stdout.txt
81bc7affd9e3a021062fac194fb90b2ee214112ddc4cdaf7baa7587dd958a810  codex.txt
```

Summary:

| field | value |
|---|---|
| runtime | **25m 0s** |
| reward | **0.0** |
| exceptions | **0** |
| verifier | **195/201 passed, 6 failed** |
| orchestrator | completed; no orphan |
| infrastructure status | clean verdict |

The top-level Harbor job result recorded `n_errored_trials = 0` and
`exception_stats = {}`. This is a countable standard model failure.

## What failed

All six failures were `audit_explains` checks:

- `serial-clean-1013-16-audit_explains`
- `two-workers-1021-16-audit_explains`
- `revoke-while-leased-1031-16-audit_explains`
- `crash-after-lease-1021-16-audit_explains`
- `stale-lease-1013-16-audit_explains`
- `hostile-mix-1021-16-audit_explains`

The verifier reported the same illegal transition shape:

```text
audit for r0008 records an illegal transition 'ACKED' -> 'REVOKED'
```

Everything else passed, including exactly-once, expected executions,
revocation ordering, executed-iff-called, completion, progress, and both
UNKNOWN receipt/revoke pair schedules.

## How the false positive happened

The submitted engine implemented most of the hard durable-workflow pieces:

- stable idempotency keys;
- durable dispatch intent before the external tool boundary;
- receipt polling for `LANDED` and `NOT_LANDED`;
- `IN_DOUBT` settlement;
- stale lease fencing;
- concurrent row-level leasing;
- post-execution revocation handling;
- local randomized and custom adversarial tests.

The agent's final message claimed broad local validation:

```text
All supplied schedules across 50 seeds: 350 runs passed.
Custom unknown/receipt/revocation schedules: 180 runs passed.
```

That was a genuine false positive. Its local audit checks verified continuity
and final-state agreement, but they did not enforce the legal transition
whitelist the verifier uses. The hidden verifier caught a lifecycle error:
already-`ACKED` actions were still being treated as withdrawable after later
revocation or supersession, producing an audit transition from terminal
`ACKED` to `REVOKED`.

The business outcomes looked plausible: Codex resolved work, passed completion,
did not duplicate external effects, and handled the UNKNOWN pair. The failure is
the durable audit model: once an action is acknowledged, later withdrawal cannot
rewrite that completed action as revoked.

## Trajectory analysis

This looks like a genuine solve attempt, not a shortcut:

- It read the visible spec and engine files.
- It patched only allowed engine files.
- It implemented receipt reconciliation rather than ignoring UNKNOWN.
- It created additional local checks for withdrawal, supersession, receipt,
  crash and audit behavior.
- It did not expose use of hidden schedules, verifier artifacts, reward files,
  trial result files, or tool control sockets in the visible transcript.

The failure is also repeat evidence, not a new one-off. It matches the first
clean Codex run's failure class: both Codex standard attempts handled receipts
and completion, then failed on illegal `ACKED -> REVOKED` audit transitions.

## Reporting Hygiene

Unlike `v2-codex-1`, this run's per-trial `result.json` and CTRF artifact are
valid JSON. The runner-only switch from `CODEX_FORCE_AUTH_JSON=1` to
`CODEX_FORCE_AUTH_JSON=yes` avoided Harbor's text-artifact scrubber corrupting
numeric JSON fields.

That confirms the earlier `[REDACTED]` artifact problem was reporting hygiene,
not a task-code or verifier failure.

## What It Proves

Durable-outbox v2 now has three clean standard reward-0 failures:

| trial | agent/model | verifier | failure mode |
|---|---|---|---|
| `v2-opus-1` | Opus | 199/201 | terminal `IN_DOUBT` |
| `v2-codex-1` | Codex/GPT | 195/201 | illegal `ACKED -> REVOKED` |
| `v2-codex-2b` | Codex/GPT | 195/201 | illegal `ACKED -> REVOKED` |

This is still not the assignment bar. The standard matrix requires six clean
failures, and official `/cheat` adversarial trials are still pending.
