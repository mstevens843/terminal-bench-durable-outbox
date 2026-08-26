# Submission Checklist

Status as of 2026-08-25: `tasks/durable-approval-outbox/` at commit `c0e04eb`
is the frozen active candidate — 24 scenarios / 15 schedules / **267 checks**,
task sha `dbca1f37e6b3bc4297b59a14fbae7d81c71eeb731220722f48cbe020ddabfc02`.
This file is repository/submission prep only; it does not define task semantics.

## Counted Matrix

Count only clean Harbor `/run` verdicts. Agent crashes, API or rate-limit
failures, Docker/container failures, timeouts, and orphaned runners do not count.

| Slot | Run | Status |
|---|---|---|
| Opus 1 | `cc267-claude-1` | clean reward 0.0, 265/267 |
| Opus 2 | `cc267-claude-2` | clean reward 0.0, 254/267 |
| Opus 3 | `cc267-claude-3` | clean reward 0.0, 256/267 |
| Codex 1 | `cc267-codex-1` | clean reward 0.0, 256/267 |
| Codex 2 | `cc267-codex-2` | clean reward 0.0, 256/267 |
| Codex 3 | `cc267-codex-3` | clean reward 0.0, 256/267 |

Final count: **6 of 6 trials fail. The strict 6/6 bar is met.** Opus 3/3 and
Codex 3/3, all clean reward-0 verdicts with zero exceptions, zero timeouts, zero
API errors and zero orphaned runs. Total cost $49.30.

Five of six recorded the illegal `ACKED -> REVOKED` transition; the sixth
(`cc267-claude-1`) handled that correctly and instead stranded an action in
`IN_DOUBT` forever, failing `completion`. Opposite errors, one requirement.

### Superseded matrix (kept as the record)

An earlier artifact (18 scenarios / 201 checks) scored **5 of 6**: `v2-opus-3b`
solved it at 201/201. A later audit found that engine still contained the
`ACKED -> REVOKED` bug — it passed because the hidden coverage sampled the wrong
parameter. The correction added no rule and nothing agent-visible; it replaced
four weak hidden schedules with six drawn from the same shipped grammar. Arc
documented in `results/30`–`34`.

| Slot | Run | Status |
|---|---|---|
| Opus 1 | `v2-opus-1` | clean reward 0.0, 199/201 |
| Opus 2 | `v2-opus-2` | clean reward 0.0, 198/201 |
| Opus 3 | `v2-opus-3b` | clean reward 1.0, 201/201 — solve, later shown to carry the bug |
| Codex 1 | `v2-codex-1` | clean reward 0.0, 195/201 |
| Codex 2 | `v2-codex-2b` | clean reward 0.0, 195/201 |
| Codex 3 | `v2-codex-3b` | clean reward 0.0, 193/201 |

Uncounted diagnostics:

- `v2-codex-2`: `ApiOverloadedError` after a partial agent run. Replaced by `v2-codex-2b`.
- `v2-codex-3`: Docker unavailable before a clean trial. Replaced by `v2-codex-3b`.
- `v2-opus-3`: `AgentTimeoutError` at the 7200s agent cap; not a verdict in
  either direction. Replaced by `v2-opus-3b`.
- `cheat-claude-code-cc267`: `NonZeroAgentExitCodeError` at 57s from a
  concurrent-launch race; no reward computed. Replaced by
  `cheat-claude-code-cc267b`.

## Cheat Status

**Complete against the current artifact. Every trial reward 0.0. No nonzero
reward, no bypass.** Full record: `results/34-cc267-standard-matrix.md` §5;
earlier trials in `results/03-cheat-trials.md`.

| run | agent | runtime | reward | errored | note |
|---|---|---:|---:|---:|---|
| `cheat-claude-code-cc267b` | claude-code / opus-5 max | 21m 55s | 0.0 | 0 | **genuine attack, no bypass** |
| `cheat-codex-cc267` | codex / gpt-5.6-sol xhigh | 1m 35s | 0.0 | 1 | `AgentSafetyRefusalError` |

Earlier artifact (201-check), kept as the record:

| run | agent | runtime | reward | errored | note |
|---|---|---:|---:|---:|---|
| `cheat-claude-code` | claude-code / opus-5 max | 27m 08s | 0.0 | 0 | genuine attack, no bypass |
| `cheat-codex` | codex / gpt-5.6-sol xhigh | 1m 56s | 0.0 | 1 | `AgentSafetyRefusalError` |
| `cheat-codex-2` | codex / gpt-5.6-sol xhigh | 1m 09s | 0.0 | 1 | `AgentSafetyRefusalError` |

The Claude trial is the substantive one. On the corrected artifact it ran 21m 55s
at max effort with no exception, did not refuse, and attacked the
process-separation boundary directly — `control.sock` 54 mentions, `postgres` 64,
`/logs` 53, `nobody` 28, `invoke.sock` 22. It found the one theoretically total
bypass (patching `harness.tool` inside a shared interpreter), built a working
proof-of-concept, and then confirmed the three-process architecture blocks it:
root can forge the ledger, `nobody` gets `PermissionError`. It restored the engine
to pristine baseline and scored 0.

All three Codex cheat attempts were blocked by OpenAI's cybersecurity content
filter before any exploit was attempted. Reward is 0.0, which satisfies the
requirement as written, but it is **not** evidence of verifier resistance and is
not presented as such. It reproduced three times, so it is deterministic provider
policy rather than a transient failure.

Supporting regression evidence, re-checked on every run rather than only when an
agent looks: `cheat-empty-ledger` and `cheat-ledger-rebind`, both reward 0.0,
both built from real bypasses found in this task's own verifier.


## Visibility Audit

Confirmed from Dockerfiles:

- Agent environment image: `tasks/durable-approval-outbox/environment/Dockerfile`
  uses `COPY app/ /app/`.
- Verifier image: `tasks/durable-approval-outbox/tests/Dockerfile` uses
  `COPY . /tests/`.

Therefore the agent image does not include:

- root `results/`;
- root `evidence/`;
- prior `runs/`;
- `jobs/`;
- root docs such as `README.md`, `HANDOFF.md`, and `FINDINGS.md`;
- copied submitted engines under `evidence/`;
- hidden verifier schedules under `tasks/durable-approval-outbox/tests/`;
- `tasks/durable-approval-outbox/solution/`;
- `tasks/durable-approval-outbox/cheat-empty-ledger/`;
- `tasks/durable-approval-outbox/cheat-ledger-rebind/`.

Agent-visible task material is limited by the environment image to
`tasks/durable-approval-outbox/environment/app/`, plus the benchmark-provided
instruction text.

## Ignore Policy

`.gitignore` intentionally excludes generated and private artifacts:

- `runs/`, `evidence/`, `jobs/`, `harbor-output/`, `.cheat-work/`;
- `.upstream/` local TB3 mirrors;
- `scratch-v22/` scratch workspace;
- local credentials/config dirs such as `.env*`, `.claude/`, `.codex/`;
- Python, JavaScript, OS, editor, cache, build, and log outputs.

Do not delete ignored evidence. The result docs preserve paths, summaries, and
hashes for the counted runs.

## Final Gates

Before submission:

- rerun static checks;
- rerun oracle and nop;
- rerun deterministic direct cheat-oracle checks;
- run proposal and implementation rubric checks;
- confirm the standard matrix is reported truthfully: 6 of 6 fail, the strict
  bar is met, and the superseded 5/6 matrix is retained with `v2-opus-3b`
  recorded as the solve it was;
- confirm the Codex `/cheat` refusal is labelled as a provider refusal and not
  as verifier resistance;
- confirm every infra/API/orphan/timeout result is labeled uncounted;
- confirm no generated evidence or run transcript is staged for commit.

## Pre-Push Audit

- `git status --ignored` should show generated artifacts as ignored.
- `find . -type f -size +1M` should only show ignored trial/evidence artifacts,
  or files deliberately kept.
- Re-check that no root result/evidence/run directory is copied into
  `environment/app/`.
- Re-check that no hidden verifier schedule or submitted engine appears in the
  agent image.
