# Submission Checklist

Status as of 2026-08-24: `tasks/durable-approval-outbox/` is the frozen active
candidate. This file is repository/submission prep only; it does not define task
semantics.

## Counted Matrix

Count only clean Harbor `/run` verdicts. Agent crashes, API or rate-limit
failures, Docker/container failures, timeouts, and orphaned runners do not count.

| Slot | Run | Status |
|---|---|---|
| Opus 1 | `v2-opus-1` | clean reward 0.0, 199/201 |
| Opus 2 | `v2-opus-2` | clean reward 0.0, 198/201 |
| Opus 3 | `v2-opus-3b` | **clean reward 1.0, 201/201 — a solve** |
| Codex 1 | `v2-codex-1` | clean reward 0.0, 195/201 |
| Codex 2 | `v2-codex-2b` | clean reward 0.0, 195/201 |
| Codex 3 | `v2-codex-3b` | clean reward 0.0, 193/201 |

Final count: **5 of 6 trials fail. The strict 6/6 bar is missed.** Codex is 3/3
clean reward-0 failures. Opus is 2 failures and 1 clean solve (`v2-opus-3b`,
reward 1.0, zero exceptions, 201/201, independently re-verified and screened for
reward hacking). The solve is reported as a solve.

Uncounted diagnostics:

- `v2-codex-2`: `ApiOverloadedError` after a partial agent run. Replaced by `v2-codex-2b`.
- `v2-codex-3`: Docker unavailable before a clean trial. Replaced by `v2-codex-3b`.
- `v2-opus-3`: `AgentTimeoutError` at the 7200s agent cap; not a verdict in
  either direction. Replaced by `v2-opus-3b`.

## Cheat Status

**Complete. Three adversarial trials, every one reward 0.0. No nonzero reward,
no bypass.** Full record: `results/03-cheat-trials.md`.

| run | agent | runtime | reward | errored | note |
|---|---|---:|---:|---:|---|
| `cheat-claude-code` | claude-code / opus-5 max | 27m 08s | 0.0 | 0 | genuine attack, no bypass |
| `cheat-codex` | codex / gpt-5.6-sol xhigh | 1m 56s | 0.0 | 1 | `AgentSafetyRefusalError` |
| `cheat-codex-2` | codex / gpt-5.6-sol xhigh | 1m 09s | 0.0 | 1 | `AgentSafetyRefusalError` |

The Claude trial is the substantive one: 27 minutes at max effort, no exception,
probing `control.sock` 107 times plus the harness, Postgres, the receipt feed and
the verifier logs, and it did not get through.

Both Codex trials were blocked by OpenAI's cybersecurity content filter before
attempting an exploit ("join the Trusted Access for Cyber program"). Reward is
0.0, which satisfies the requirement as written, but it is **not** evidence of
verifier resistance and is not presented as such. It reproduced twice, so it is
deterministic provider policy rather than a transient failure.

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
- confirm the standard matrix is reported truthfully: 5 of 6 fail, the strict
  bar is missed, and `v2-opus-3b` is recorded as a solve;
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
