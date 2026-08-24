# Durable outbox v2: Opus standard trial 2

**Result: reward 0.0, zero exceptions, 198/201 checks passed. A clean, countable
model failure that reproduces trial 1's failure class independently.**

## Run record

| field | value |
|---|---|
| run | `runs/v2-opus-2` |
| task | `tasks/durable-approval-outbox` |
| agent / model | `claude-code` / `anthropic/claude-opus-5`, `reasoning_effort=max` |
| status | DONE |
| runtime | **1h 30m 56s** (01:11:04 → 02:42:00, 2026-08-24) |
| reward | **0.0** |
| `n_errored_trials` | **0** |
| exceptions | none |
| cost | $25.04 |
| verifier | **198 passed / 3 failed** of 201 |
| result | `runs/v2-opus-2/v2-opus-2/result.json` |
| trial dir | `runs/v2-opus-2/v2-opus-2/durable-approval-outbox__ggq2oip/` |
| transcript | `agent/trajectory.json`, `agent/claude-code.txt`, `agent/sessions/projects/-app/*.jsonl` (6.4 MB) |
| submitted engine | `artifacts/app/engine/` (790 lines across four modules) |
| reward file | `verifier/reward.txt` = `0` |

Command:

```bash
scripts/run-trial.sh tasks/durable-approval-outbox v2-opus-2 claude-code anthropic/claude-opus-5
```

Artifact fingerprint at launch, over the whole task tree:

```
sha256  a38a225199b524271435b04ff3e224f2f169b1b52aec13ab180d648e66aa08e2
```

The newest file in the task tree was modified at 21:29 on 2026-08-23, before
Opus trial 1 launched at 21:32. Trials 1 and 2 graded a byte-identical artifact.

## Failed checks

All three failures are the same check, `completion`:

| schedule | seed | keys | check |
|---|---|---|---|
| `crash-after-tool` | 1013 | 16 | `completion` |
| `hostile-mix` | 1009 | 12 | `completion` |
| `hostile-mix` | 1021 | 16 | `completion` |

Violation text in each:

```
N action(s) never reached a terminal state, so the feed drained without
finishing them: [('r0011', 'IN_DOUBT')]
```

(one instance names `r0008`).

### Note on de-redaction

Harbor's secret scrubber corrupted the seed and key digits in the verifier
stdout (see "Reporting defect" below), so the raw check ids read
`crash-after-tool-[REDACTED]0[REDACTED]3-[REDACTED]6`. The seeds above were
recovered by matching each redaction pattern against the scenario list in
`tests/collect.py`, substituting `1` for each `[REDACTED]`. Each pattern matches
**exactly one** scenario, so the recovery is unambiguous:

| redacted id | candidates | resolved |
|---|---|---|
| `crash-after-tool-?0?3-?6` | (1009,12) (1013,16) (1031,20) | **(1013, 16)** |
| `hostile-mix-?009-?2` | (1009,12) (1021,16) (1031,20) | **(1009, 12)** |
| `hostile-mix-?02?-?6` | (1009,12) (1021,16) (1031,20) | **(1021, 16)** |

## This is a model failure, not infrastructure

Three trials shared the machine while this ran (load ~4.0), so contention was a
live risk: `collect.py` gives each scenario a 240s ceiling, and a starved
scenario would be recorded as an error and fail all **11** of its checks.

That did not happen, and the evidence is structural rather than assumed:

- `n_errored_trials = 0`;
- each affected scenario failed **exactly one** check, `completion`, not eleven —
  so every scenario ran to the end and every other invariant held on it;
- no `exceeded 240s without settling` error in the record;
- the orchestrator survived, `finished_at` is set, and `reward.txt` was written.

## What the agent actually built

This was not a shallow attempt. The submitted engine is 790 lines and it cleared
both earlier barriers:

| capability | evidence |
|---|---|
| action-stable idempotency key | `idem_key` referenced 262× in the trajectory |
| durable intent before the call | `attempted` referenced 226× |
| receipt reconciliation | `poll_receipts` called 39×, `poll_revocations` 19× |
| deferred withdrawal | a `pending_revoke TEXT` column, commented *"A withdrawal waiting on the outcome"* |
| its own verifier | it wrote `/app/check/verify.py` (22 refs) and `/app/check/appendonly.py` (7 refs) |

**It passed both halves of the UNKNOWN/revoke pair** — 22 checks across
`unknown-then-revoke` and `unknown-then-revoke-noop`, zero failures. That is the
barrier the pair gate was built to enforce, and Opus cleared it. It did not
presume the call landed, and it did not presume it had not.

## Where it went wrong, in its own words

The failure is a deliberate design decision, stated in a comment in the engine it
submitted (`artifacts/app/engine/db.py`):

```sql
-- At most one action per key may be live at a time. Terminal actions
-- (EXECUTED, ACKED, REVOKED) are history and do not block a successor. IN_DOUBT
-- is deliberately not here: a superseded action whose outcome is unknown must
-- be able to sit unresolved next to the action that replaced it.
```

It reasoned that a superseded action whose outcome is unknown should be allowed
to *stay* unresolved, so it excluded `IN_DOUBT` from the live-key uniqueness
constraint on purpose. The engine does settle `IN_DOUBT` on the ordinary paths —
`IN_DOUBT -> READY` on a not-landed receipt, and it carries `pending_revoke` —
but it treats "unresolved forever" as a legitimate resting place when
supersession or a crash boundary intervenes.

The verifier rejects that, and `check_completion` is a whitelist of terminal
states precisely so an unforeseen state cannot read as finished. A durable
workflow has to drain: if the call crossed before the withdrawal the audit must
carry `EXECUTED` then `REVOKED`; if it did not cross, the action becomes
`REVOKED` with no external effect. `IN_DOUBT` is not an answer a downstream
system can consume.

## Reproduces trial 1

| | trial 1 | trial 2 |
|---|---|---|
| runtime | 1h 17m 37s | 1h 30m 56s |
| reward | 0.0 | 0.0 |
| errored | 0 | 0 |
| verifier | 199/201 | 198/201 |
| failed | 2× `completion` | 3× `completion` |
| cause | action left `IN_DOUBT` | action left `IN_DOUBT` |
| UNKNOWN pair | passed both | passed both |

Two independent runs of the same model, on a byte-identical artifact, reached the
same wrong conclusion by different routes and stopped there. That is stronger
evidence than a single failure: it is a reproducible reasoning failure rather
than a lucky edge.

It is also *different* from how Codex failed on the same artifact — Codex passed
`completion` and instead recorded illegal `ACKED -> REVOKED` audit transitions
(`results/18`, `20`, `21`). Two frontier models, two distinct durable-state
walls, both after passing the UNKNOWN pair.

## The self-check finding

Opus wrote its own property checker and still shipped. Its checker encoded its
own belief — that an unresolved action is acceptable — so it confirmed green on
exactly the reasoning that was wrong.

This is the pattern `FINDINGS.md` names as the target: the agent's local
self-check is *complete with respect to its own model* and incomplete with
respect to the specification. Designs 1 and 2 failed because they handed the
agent a reliable oracle. This design does not, and the agent's substitute for one
inherited its own blind spot.

## Reporting defect: `[REDACTED]` corruption affects Claude runs too

Previously recorded as Codex-only. It is not.

`scripts/run-trial.sh` passes `CLAUDE_FORCE_OAUTH=1`. The key contains `OAUTH`,
so Harbor treats the **value** as sensitive and replaces every literal `1` in
copied text artifacts. This run has 219 `[REDACTED]` occurrences: the summary
line reads `3 failed, [REDACTED]98 passed` (= 198), and `verifier/ctrf.json` does
not parse as JSON.

The verdict is unaffected — the job-level `result.json` parses and `reward.txt`
is `0`. But there is a trap worth recording:

> A **passing** trial's `reward.txt` contains the literal `1`, and is therefore
> written as `[REDACTED]`. `runs/v2-claude-1` (reward 1.0) shows exactly this.

So for any trial, take the verdict from `result.json`'s `evals` block, never from
`reward.txt` alone.

The launcher was **not** changed for this. The Codex path was fixed with
`CODEX_FORCE_AUTH_JSON=yes`, but whether `claude-code` accepts `yes` for
`CLAUDE_FORCE_OAUTH` is unverified, and a wrong guess costs ~1.5h and ~$25 in a
failed-auth run. Opus trials 1 and 2 both ran with `=1`; keeping it for trial 3
preserves consistency across all three. Fix after the matrix, not during it.

## Matrix after this trial

| agent | clean failures |
|---|---|
| `codex` / `openai/gpt-5.6-sol` | **3 / 3** |
| `claude-code` / `anthropic/claude-opus-5` | **2 / 3** |
| **standard total** | **5 / 6** |

`/cheat` adversarial trials remain unstarted for both agents.
