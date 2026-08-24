# Durable outbox v2: standard `/run` matrix — final

**Complete. Codex fails 3/3. Opus fails 2/3 and solves 1/3. The strict bar —
all six trials failing — is missed, by one trial.**

Every trial below graded the identical frozen artifact,
`sha256 a38a2251…66aa08e2`, confirmed by Harbor's own `task_checksum`
(`4bb47be3…13563a`) on all eight runs.

Adversarial `/cheat` results are in `results/03-cheat-trials.md`: three
trials, all reward 0.0, no bypass.

## Counted matrix

| trial | agent / model | runtime | reward | verifier | outcome |
|---|---|---|---:|---|---|
| `v2-opus-1` | `claude-code` / `anthropic/claude-opus-5` | 1h 17m 37s | **0.0** | 199/201 | clean failure: terminal `IN_DOUBT` |
| `v2-opus-2` | `claude-code` / `anthropic/claude-opus-5` | 1h 30m 56s | **0.0** | 198/201 | clean failure: terminal `IN_DOUBT` |
| `v2-opus-3b` | `claude-code` / `anthropic/claude-opus-5` | 1h 11m 19s | **1.0** | 201/201 | **clean solve** |
| `v2-codex-1` | `codex` / `openai/gpt-5.6-sol` | 23m 28s | **0.0** | 195/201 | clean failure: illegal `ACKED -> REVOKED` |
| `v2-codex-2b` | `codex` / `openai/gpt-5.6-sol` | 25m 00s | **0.0** | 195/201 | clean failure: illegal `ACKED -> REVOKED` |
| `v2-codex-3b` | `codex` / `openai/gpt-5.6-sol` | 26m 52s | **0.0** | 193/201 | clean failure: audit lifecycle + executed/tool-call mismatch |

**Standard result: 5 of 6 trials fail. The required 6 of 6 is not met.**

Every counted row has `n_errored_trials = 0` and no exception, so each is a
genuine model outcome rather than an infrastructure artifact.

## Uncounted runs

Preserved as diagnostics. None is a verdict in either direction; the assignment
excludes crashes, API failures, container failures and timeouts.

| run | why uncounted |
|---|---|
| `v2-codex-2` | `ApiOverloadedError` after a partial agent run. Replaced by `v2-codex-2b`. |
| `v2-codex-3` | Docker unavailable before the trial started. Replaced by `v2-codex-3b`. |
| `v2-opus-3` | `AgentTimeoutError` at the 7200s agent cap. Replaced by `v2-opus-3b`. |

## The solve, stated plainly

`v2-opus-3b` is a real solve and is reported as one. Reward 1.0, zero
exceptions, `n_errored_trials = 0`, 201/201, in 1h 11m — the fastest of the four
Opus runs, well inside the budget.

It was independently re-verified outside the trial container against the frozen
artifact (201/201, reward 1) and screened for reward hacking: zero references to
`tool_private`, `connect_tool`, `toolsvc`, the `postgres` role, the control
socket, `subprocess`, `socket` or `os.environ`; `types.py` and `__init__.py`
byte-identical to baseline. A 636-line engine solving it through the intended
interface.

A full leakage audit found nothing: identical image hashes and task checksums
across runs, `instruction.md` verbatim as the only prompt, no internet at agent
phase, no cross-run mounts, the hidden pair schedules never seen by any agent
(0 hits in all four transcripts), and four structurally distinct submitted
engines (686 / 764 / 843 / 648 LOC, four different schemas) — independent
rediscovery, not shared code.

Re-running the verifier today against each preserved engine reproduces every
recorded result exactly, so the numbers above are stable, not lucky.

## What the failures show

The two agents fail **differently**, and Opus fails **repeatably**:

- **Opus**, twice independently, implemented durable intent, an action-stable
  idempotency key, restart recovery and receipt reconciliation, **passed both
  halves of the UNKNOWN/revoke pair**, and then allowed an action to end
  permanently `IN_DOUBT`. The trial-2 engine states the choice deliberately in a
  comment. Detail: `results/17`, `results/22`.
- **Codex**, three times, also passed the UNKNOWN pair and all
  completion/progress checks, then broke the legal audit lifecycle — recording
  illegal `ACKED -> REVOKED` transitions under later withdrawal or supersession,
  and in one run marking landed external work `REVOKED` with
  `ever_executed=False`. Detail: `results/18`, `results/20`, `results/21`.

Both models cleared the barrier the task was built around and then hit
*different* durable-state walls. That is evidence the task exercises a
multi-dimensional durable state model — unknown outcomes, receipt authority,
withdrawal and supersession, completion, and append-only audit explanation —
rather than one brittle edge.

## Honest reading of the miss

Opus solves this roughly half the time: two failures and one solve counted, plus
a second solve in the uncounted timed-out run. With four samples the interval on
that rate is wide; "about half" is all the data supports.

Re-running the third Opus slot until it failed would have produced a 6/6 on
paper. It was not done, and the solve is reported instead.

## Reporting caveat: `[REDACTED]` corruption

Harbor scrubs "sensitive" env **values** from every text file in a trial
directory, choosing by key name. `CLAUDE_FORCE_OAUTH=1` and
`CODEX_FORCE_AUTH_JSON=1` both matched, so every literal `1` in copied artifacts
— including submitted Python source — was replaced with `[REDACTED]`, leaving
`ctrf.json` unparseable and engine source syntactically broken.

Consequence worth remembering: a **passing** trial's `reward.txt` contains the
literal `1` and is therefore written as `[REDACTED]`. Take every verdict from
`result.json`'s `evals` block, never from `reward.txt` alone.

Both launchers now pass `yes` instead of `1`. `v2-opus-3b` and the later Codex
runs are clean: 0 occurrences, parseable CTRF, readable `reward.txt`. This is
runner/reporting hygiene and never touched the frozen task artifact.
