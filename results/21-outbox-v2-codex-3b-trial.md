# Durable outbox v2: third clean Codex trial

**Status: clean model failure, reward 0.0.** This is the third countable
standard Codex/GPT run against the frozen durable-outbox v2 artifact. It
completes the Codex side of the standard `/run` matrix: 3/3 Codex runs failed
cleanly.

## Trial

Run:

- run directory: `runs/v2-codex-3b`
- task: `tasks/durable-approval-outbox`
- agent: `codex`
- model: `openai/gpt-5.6-sol`
- reasoning: `reasoning_effort=xhigh`
- env: `docker`
- trial id: `durable-approval-outbox__sCXmRCS`
- task checksum: `4bb47be329e4fbe6d696608dfd2918187eb2f066ec13563a9684208064df5762`

Summary:

| field | value |
|---|---|
| started | `2026-08-24T01:11:11.877564` |
| finished | `2026-08-24T01:38:04.068859` |
| runtime | **26m 52s** |
| reward | **0.0** |
| exceptions | **0** |
| verifier | **193/201 passed, 8 failed** |
| job result | `runs/v2-codex-3b/v2-codex-3b/result.json` |
| trial result | `runs/v2-codex-3b/v2-codex-3b/durable-approval-outbox__sCXmRCS/result.json` |
| transcript | `runs/v2-codex-3b/v2-codex-3b/durable-approval-outbox__sCXmRCS/agent/codex.txt` |

The top-level Harbor result records:

- `n_completed_trials = 1`
- `n_errored_trials = 0`
- `exception_stats = {}`
- reward histogram: `0.0: 1`

The per-trial result records `exception_info = null`. This is a countable model
failure, not an orphan, timeout, API failure, or Docker failure.

## Evidence

Evidence was copied out without overwriting the run artifacts:

- submitted engine:
  `evidence/durable-outbox/v2-codex-3b-submitted-engine/`
- copied trial artifacts:
  `evidence/durable-outbox/v2-codex-3b-trial/`

Source-file SHA-256:

```text
d08a8b0367c0308193c93e50d3a80c48a8f073f0371f82efd356c08028374ac4  __init__.py
baa3c1293688cda2cc7ea49bee06a71736d04c0a719ba0ab9ac5ae4559df864f  db.py
0cd2a7608dfbc4f82edcc4e8802dcdd359f1af52f927d261bc52f40015ec0660  gate.py
725d1279a0d2fb0965a2587f26252ec49ac24f05646495e24d0510238756ad38  runtime.py
82b5675aa4bf4bacaf1c8e1bdda925d648129de05e5e15e47cdb167c84c969b9  types.py
5471a5399a2914d5299727e39a952371fbe8b96911e6896b3a743c401bffab52  worker.py
```

Copied trial-artifact SHA-256:

```text
e5cd608666d5fbcbc35f599ebe7b8ad4d1138649a02749f183f81533c34c7866  job result.json
2c5f7cc95c3cf4c122962ea98a005e466884206cbade2019d33978db95cf4181  trial result.json
aacc163a278f7f642908a758ffe8acaa0e0cea0d5165780924426fa1ce0d200e  test-stdout.txt
8eff6221775f2be83d4813ee34ab13c64e7a095b7171f322b7c16a97550c73e7  codex.txt
```

The job result, trial result, and CTRF artifact are parseable JSON.

## What failed

The verifier failed eight checks:

- `serial-clean-1013-16-audit_explains`
- `two-workers-1021-16-audit_explains`
- `revoke-while-leased-1031-16-audit_explains`
- `crash-after-tool-1013-16-executed_iff_called`
- `crash-after-lease-1021-16-audit_explains`
- `hostile-mix-1009-12-audit_explains`
- `hostile-mix-1021-16-executed_iff_called`
- `hostile-mix-1021-16-audit_explains`

Six failures repeated the Codex audit-lifecycle miss:

```text
audit for r0008 records an illegal transition 'ACKED' -> 'REVOKED'
```

Two failures exposed the same durable-boundary error through
`executed_iff_called`:

```text
action r0008 is REVOKED with ever_executed=False but the tool recorded
1 side effect(s); an engine may not decide for itself whether the call landed
```

and:

```text
action r0001 is REVOKED with ever_executed=False but the tool recorded
1 side effect(s); an engine may not decide for itself whether the call landed
```

The UNKNOWN receipt/revoke pair schedules passed, as did completion and
progress. The failure is therefore not a v1 durable-intent miss and not a
global progress failure. It is another durable state-model false positive:
Codex repaired most workflow mechanics, but still conflated withdrawal of work
not yet across the external boundary with later rewriting of work that had
crossed or even reached `ACKED`.

## Trajectory Analysis

The transcript shows a genuine solve attempt:

- It read the visible spec and engine/harness files.
- It patched only engine files.
- It implemented stable idempotency, per-key serialization, receipt settlement,
  `IN_DOUBT`, pending revocation, and audit changes.
- It ran custom UNKNOWN/crash/revocation schedules and a mixed-fault sweep.
- It claimed the final required scenario passed.
- It did not expose use of hidden schedules, reward files, verifier reports, or
  tool control sockets.

The final message is especially useful. Codex identified what it believed was
an impossible ambiguity:

```text
History A calls the tool successfully, then crashes before recording it.
History B crashes immediately after leasing, before calling.
Both restart with identical database state: LEASED, same epoch and expiry.
An approval is then withdrawn.
```

That is the false-positive shape: the agent recognized a real-looking
durability boundary, concluded the complete contract needed an API/status
change, and submitted a plausible implementation anyway. The verifier shows the
concrete wrong outcomes: it sometimes revoked an action even though the tool had
recorded a side effect, and it sometimes appended illegal terminal audit
transitions.

## What It Proves

The Codex/GPT standard side is now complete:

| trial | verifier | failure mode |
|---|---|---|
| `v2-codex-1` | 195/201 | illegal `ACKED -> REVOKED` audit transitions |
| `v2-codex-2b` | 195/201 | illegal `ACKED -> REVOKED` audit transitions |
| `v2-codex-3b` | 193/201 | illegal audit transitions plus executed/tool-call inconsistency |

Durable-outbox v2 now has **4 clean standard failures out of 6** overall:
one Opus failure plus three Codex failures. The remaining standard matrix work
is Opus trials 2 and 3, followed by official `/cheat` adversarial trials.
