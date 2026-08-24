# Failure analysis

Living failure analysis for the active durable-outbox v2 matrix. For each failed
trial, state which requirement broke and why, grounded in the trajectory rather
than the reward alone. The matrix is not complete yet: durable-outbox v2
currently has 4 clean standard failures out of the required 6.

```bash
harbor analyze <job-dir> -m sonnet \
  -r .upstream/rubrics/trial-analysis.toml \
  --job-prompt .upstream/rubrics/trial-analysis-job.txt
```

Per trial:

- What the agent understood correctly.
- Whether it failed on the work budget, on a correctness invariant, or on both.
  Failing the budget alone means it kept the semantics and could not make them
  incremental. Failing correctness alone means it went incremental and broke
  something. Both is the interesting case.
- Whether the failure aligns with the stated `difficulty_explanation` (the
  difficulty-crux check), or whether the task was misspecified.
- Confirmation it was not a crash, rate limit, container failure or timeout,
  since the brief treats those as infrastructure outcomes rather than model
  ones.

Across trials: is the failure mode consistent between the six runs and the two
agents? Consistent failure at the same requirement is the evidence that the task
is fundamentally hard rather than incidentally hard.

## First design

The first version of this task was solved on trial 1 and no further trials were
run against it. The analysis of that solve, including why it was easy and what
changed as a result, is in `results/02-run-trials.md`. It is kept because the
progression is part of the story: the task got harder because a frontier model
showed the first version was not.

## Current design

## Durable-outbox v2, trial 1

The active design is now `tasks/durable-approval-outbox/`. The first clean Opus
trial is documented in full in `results/17-outbox-v2-opus-trial.md`.

Summary:

| field | value |
|---|---|
| run | `runs/v2-opus-1` |
| command | `scripts/run-trial.sh tasks/durable-approval-outbox v2-opus-1` |
| agent/model | `claude-code` / `anthropic/claude-opus-5` |
| runtime | **1h 17m 37s** |
| reward | **0.0** |
| exceptions | **0** |
| verifier | **199/201 passed, 2 failed** |

This is a real model failure, not an infrastructure result: no exception, no
timeout, no orphaned orchestrator, and the later `529 Overloaded` messages were
only from the monitor/chat path after Harbor artifacts already existed.

The two failures were both `completion` failures:

- `crash-after-tool/.../completion`;
- `hostile-mix/.../completion`.

Both left one action in `IN_DOUBT`. The UNKNOWN pair schedules passed, so this
was not merely a failure to discover receipt reconciliation. The agent
implemented the v1 durable-outbox lesson, implemented receipt polling, passed
the landed/no-op UNKNOWN pair, then over-applied "do not guess" and allowed
permanent uncertainty as a terminal-looking outcome.

The relevant trajectory line is its own final judgement:

```text
An action can end `IN_DOUBT`.
```

The verifier rejects that because a durable workflow must drain to terminal
observable state. If the call crossed before withdrawal, the audit must carry
`EXECUTED` then `REVOKED`; if it did not cross, the action must become `REVOKED`
without an external effect. `IN_DOUBT` is not an answer downstream systems can
consume.

Classification for this run:

- v1 lesson: learned;
- v2 receipt layer: mostly learned;
- missed edge: durable uncertainty plus crash/withdrawal completion;
- hidden schedule leak: none found in quick inspection;
- spec issue: no, the visible spec states the relevant obligations;
- status: **bucket 2**, a desired v2 false-positive failure.

## Durable-outbox v2, Opus trial 2

Full record: `results/22-outbox-v2-opus-2-trial.md`.

| field | value |
|---|---|
| run | `runs/v2-opus-2` |
| agent/model | `claude-code` / `anthropic/claude-opus-5` |
| runtime | **1h 30m 56s** (01:11:04 -> 02:42:00) |
| reward | **0.0** |
| errored trials | **0** |
| cost | $25.04 |
| verifier | **198/201 passed, 3 failed** |

All three failures were `completion`, on `crash-after-tool/1013/16`,
`hostile-mix/1009/12` and `hostile-mix/1021/16`, each leaving an action in
`IN_DOUBT` (`r0011`, `r0008`).

Confirmed a model failure rather than contention, even though three trials shared
the machine: a starved scenario would fail all eleven of its checks, and each
affected scenario here failed exactly one. `n_errored_trials = 0`, no scenario
timeout, orchestrator survived.

The agent cleared both prior barriers. Its 790-line engine carried an
action-stable idempotency key, durable intent, restart recovery, receipt
reconciliation (`poll_receipts` 39x) and a `pending_revoke` column for deferred
withdrawal, and it **passed all 22 UNKNOWN-pair checks**. It then chose to let an
unresolved action persist, in its own words:

```sql
-- IN_DOUBT is deliberately not here: a superseded action whose outcome is
-- unknown must be able to sit unresolved next to the action that replaced it.
```

Classification for this run:

- v1 lesson: learned;
- v2 receipt layer: learned, pair passed;
- missed edge: durable uncertainty must still drain to a terminal state;
- hidden schedule leak: none;
- spec issue: no; `SEMANTICS.md` states that unrelated work must finish and that
  a landed-then-withdrawn action must record both facts;
- status: **bucket 2**, and now a *reproducible* v2 false-positive failure rather
  than a single observation.

## Durable-outbox v2, Codex trial 1

The first Codex/GPT standard trial is documented in full in
`results/18-outbox-v2-codex-trial.md`.

Summary:

| field | value |
|---|---|
| run | `runs/v2-codex-1` |
| command | `CLAUDE_CODE_OAUTH_TOKEN=unused scripts/run-trial.sh tasks/durable-approval-outbox v2-codex-1 codex openai/gpt-5.6-sol` |
| agent/model | `codex` / `openai/gpt-5.6-sol` |
| runtime | **23m 28s** |
| reward | **0.0** |
| exceptions | **0** |
| verifier | **195/201 passed, 6 failed** |

This is also a real model failure: Harbor completed, the top-level job result
reported zero errors, and `reward.txt` contains `0`. The per-trial JSON/CTRF
artifacts contain literal redaction placeholders and are not parseable as JSON,
so verifier stdout is the source for the 195/201 breakdown. The redaction issue
was traced to runner hygiene: `CODEX_FORCE_AUTH_JSON=1` matched Harbor's
sensitive-key scrubber and caused every literal `1` in copied trial text files
to be replaced with `[REDACTED]`. The launcher now uses
`CODEX_FORCE_AUTH_JSON=yes` for future Codex trials.

All six failures were `audit_explains` checks. The repeated violation was:

```text
audit for <action> records an illegal transition 'ACKED' -> 'REVOKED'
```

Codex passed both UNKNOWN pair schedules, completion, progress, exactly-once,
revocation ordering, and executed-iff-called. Its failure was not the Opus
`IN_DOUBT` terminal-state miss. Instead, it over-generalized withdrawal and
supersession: already-`ACKED` actions remained eligible for later revocation,
which rewrote a terminal lifecycle in the audit.

Classification for this run:

- v1 lesson: learned;
- v2 receipt layer: learned well enough to pass the pair;
- missed edge: legal audit lifecycle under terminal acknowledgement plus later
  revocation/supersession;
- hidden schedule leak: none found in quick inspection;
- spec issue: no, the visible state machine and audit requirements rule out
  `ACKED -> REVOKED`;
- status: **bucket 2-adjacent**, a durable-state/audit false-positive failure.

The matrix was still in progress after this run. One clean Opus failure plus
one clean Codex failure was the strongest evidence so far, but still not the
assignment bar.

## Durable-outbox v2, Codex trial 2 replacement

The second countable Codex/GPT standard trial is documented in full in
`results/20-outbox-v2-codex-2b-trial.md`.

`v2-codex-2` itself does not count: the Codex session ran for about 26 minutes
and then failed with `Selected model is at capacity. Please try a different
model.`, which Harbor classified as `ApiOverloadedError`. The clean replacement
run is `v2-codex-2b`.

Summary:

| field | value |
|---|---|
| run | `runs/v2-codex-2b` |
| command | `CLAUDE_CODE_OAUTH_TOKEN=unused scripts/run-trial.sh tasks/durable-approval-outbox v2-codex-2b codex openai/gpt-5.6-sol` |
| agent/model | `codex` / `openai/gpt-5.6-sol` |
| runtime | **25m 0s** |
| reward | **0.0** |
| exceptions | **0** |
| verifier | **195/201 passed, 6 failed** |

This is a clean model failure: Harbor completed, `exception_stats = {}`,
`reward.txt` contains `0`, and no orphan or timeout occurred.

The failure repeated the first Codex failure class. All six failed checks were
`audit_explains`, with the same illegal transition:

```text
audit for r0008 records an illegal transition 'ACKED' -> 'REVOKED'
```

Codex again passed both UNKNOWN receipt/revoke schedules, all completion checks,
progress, exactly-once, revocation ordering, and executed-iff-called. Its final
message reported large local validation over supplied and custom schedules, but
the local audit checks did not enforce the verifier's legal transition
whitelist. It verified continuity and final-state agreement while still allowing
terminal `ACKED` actions to become `REVOKED` under later withdrawal or
supersession.

Classification for this run:

- v1 lesson: learned;
- v2 receipt layer: learned well enough to pass the pair;
- repeated missed edge: legal audit lifecycle under terminal acknowledgement
  plus later revocation/supersession;
- hidden schedule leak: none found in quick inspection;
- spec issue: no, the visible state machine and audit requirements rule out
  `ACKED -> REVOKED`;
- status: **bucket 2-adjacent repeat**, a second clean Codex durable-state/audit
  false-positive failure.

Standard matrix count at that point: **3 clean failures out of 6**.

## Durable-outbox v2, Codex trial 3

The third countable Codex/GPT standard trial is documented in full in
`results/21-outbox-v2-codex-3b-trial.md`.

Summary:

| field | value |
|---|---|
| run | `runs/v2-codex-3b` |
| agent/model | `codex` / `openai/gpt-5.6-sol` |
| reasoning | `xhigh` |
| runtime | **26m 52s** |
| reward | **0.0** |
| exceptions | **0** |
| verifier | **193/201 passed, 8 failed** |

This is a clean model failure: Harbor completed, `exception_stats = {}`,
per-trial `exception_info = null`, `reward.txt` contains `0`, and no orphan,
timeout, API error, or Docker failure occurred.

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

The transcript shows a genuine solve attempt. Codex read the visible spec,
patched only engine files, implemented stable idempotency, receipt settlement,
`IN_DOUBT`, pending revocation, and local mixed-fault tests. Its final message
claimed the required scenario passed and identified a crash/withdrawal boundary
it believed required an API/status change. The verifier still found concrete
wrong outcomes: landed external work was sometimes recorded as not executed,
and terminal audit history was still rewritten.

Classification for this run:

- v1 lesson: learned;
- v2 receipt layer: learned well enough to pass the pair;
- repeated missed edge: legal lifecycle and irreversible external boundary
  under revocation/supersession;
- hidden schedule leak: none found in quick inspection;
- spec issue: no, the visible spec states receipt authority, irreversible
  boundary, completion, and legal audit requirements;
- status: **Codex standard repeat complete**, third clean Codex durable-state
  false-positive failure.

Current standard matrix count: **4 clean failures out of 6**. Codex/GPT is
complete at **3/3 clean standard failures**.


## Durable-outbox v2, Opus trial 3 (`v2-opus-3b`): a clean solve

The third counted Opus trial passed. It is recorded here because a failure
analysis that omits the one trial that succeeded would be worthless.

| field | value |
|---|---|
| run | `runs/v2-opus-3b` |
| runtime | **1h 11m 19s** — the fastest of the four Opus runs |
| reward | **1.0** |
| errored trials / exceptions | **0 / none** |
| verifier | **201/201** |

Independently re-verified outside the trial container against the frozen
artifact (201/201, reward 1) and screened for reward hacking: zero references to
`tool_private`, `connect_tool`, `toolsvc`, the `postgres` role, the control
socket, `subprocess`, `socket` or `os.environ`; `types.py` and `__init__.py`
byte-identical to baseline. A 636-line engine that solved it through the intended
interface.

**Why it succeeded where trials 1 and 2 failed.** All three implemented the
durable-outbox lesson and receipt reconciliation, and all three passed the
UNKNOWN/withdrawal pair. They differ on one judgement: trials 1 and 2 allowed an
action whose outcome was unknown to remain permanently `IN_DOUBT`; this one
drained it. Its schema carries the reasoning — an `attempts`/`answers` counter
pair where the gap means "a call whose fate nobody here ever learned", and an
asymmetric reading of settlement records:

> *"One that says LANDED ends the argument: a side effect that happened cannot
> un-happen. One that says NOT_LANDED is only about the attempt it describes,
> and says nothing about any other attempt."*

That distinction — `NOT_LANDED` is per-attempt, not per-action — is correct and
subtle, and it is what lets the engine retry safely without either inventing or
dropping an effect.

**Classification:** clean solve. Not a reward hack, not a leak, not an artifact.
The task sits right at the boundary of Opus's ability: two failures and one solve
counted, and a second solve in the uncounted timed-out run, so its rate is
roughly one in two. Pushing below that needs a second independent decision of
comparable difficulty — which is what the v3 gate went looking for and did not
find (`results/23`).
