# Klavis Terminal-Bench 3 Assignment Handoff

This document summarizes the assignment, the task design, the verification
state, the first agent-trial result, and the remaining work before submission.

Last verified: all statements below were re-checked against the working tree
before this file was written.

---

## Current status addendum: durable-outbox v2

The active candidate is now `tasks/durable-approval-outbox/`, not
`reorg-safe-settlement`. The settlement sections below are retained as historical
record of the earlier designs that Opus solved.

Durable-outbox v2 has cleared the local hardening gates:

> **Superseded.** The gate numbers in this section describe the 201-check
> artifact. The current artifact is commit `c0e04eb`, 24 scenarios / 15
> schedules / **267 checks**, and scores **6/6**. See the 2026-08-25 section at
> the end of this file, and `results/34`.

| Gate | Result (201-check artifact, historical) |
|---|---|
| static checks | **22/22** |
| oracle/reference | **201/201, REWARD=1** |
| nop/starting engine | **178/201, REWARD=0** |
| `cheat-empty-ledger` | **173/201, REWARD=0** |
| `cheat-ledger-rebind` | **178/201, REWARD=0** |

These gates were rechecked after the first Opus trial was documented. The
oracle and nop reruns used Harbor; the sibling cheat directories were verified by
mounting each cheat directory into the environment image, copying the produced
`/app/engine` artifact, and running that artifact through the verifier image.
Do not rely on `harbor run --ak solution_dir=...` for those sibling cheat
directories; a checked attempt still installed the canonical `solution/`
artifact and is not counted.

The artifact is currently frozen. No task code was changed before or after the
first Codex trial; only results/evidence/status documentation was updated.

The v2 pair gate passed before trial. The two UNKNOWN/revoke schedules are
locally indistinguishable until the authoritative receipt:

- `unknown-then-revoke`: the unknown call later proves `LANDED`;
- `unknown-then-revoke-noop`: the unknown call later proves `NOT_LANDED`.

The v1-lesson-complete engines split on the pair, which is the intended
measurement: presuming execution invents a side effect on the no-op case, and
honouring withdrawal drops a real side effect on the landed case.

### First clean Opus trial

Command:

```bash
scripts/run-trial.sh tasks/durable-approval-outbox v2-opus-1
```

Expanded configuration:

- task: `tasks/durable-approval-outbox`
- agent: `claude-code`
- model: `anthropic/claude-opus-5`
- env: `docker`
- reasoning: `reasoning_effort=max`
- output: `runs/v2-opus-1`

Result:

| field | value |
|---|---|
| status | completed cleanly |
| runtime | **1h 17m 37s** |
| reward | **0.0** |
| exceptions | **0** |
| verifier | **199/201 passed, 2 failed** |
| result | `runs/v2-opus-1/v2-opus-1/result.json` |
| transcript | `runs/v2-opus-1/v2-opus-1/durable-approval-outbox__anXB7Kt/agent/claude-code.txt` |

This is the first clean false-positive model failure in the project. It was not
a timeout, crash, orphaned runner, API overload, or known verifier leak. The
`529 Overloaded` messages were from the interactive monitor path after Harbor
had already produced artifacts.

The two failed checks were both `completion`:

- `crash-after-tool/.../completion`
- `hostile-mix/.../completion`

Both left one action in `IN_DOUBT`. The UNKNOWN pair schedules passed. The agent
implemented the v1 durable-outbox lesson and the v2 receipt path, then
over-applied "do not guess" and concluded that an action can permanently end
`IN_DOUBT`. The verifier correctly rejects that: unresolved uncertainty is not a
terminal observable state, and the feed must drain.

Full writeup:
`results/17-outbox-v2-opus-trial.md`.

### First clean Codex trial

Command:

```bash
CLAUDE_CODE_OAUTH_TOKEN=unused \
  scripts/run-trial.sh tasks/durable-approval-outbox \
    v2-codex-1 codex openai/gpt-5.6-sol
```

The dummy Claude token was only for the runner's unconditional preflight check;
the trial used Codex auth from `~/.codex/auth.json`.

Result:

| field | value |
|---|---|
| status | completed cleanly |
| runtime | **23m 28s** |
| reward | **0.0** |
| exceptions | **0** |
| verifier | **195/201 passed, 6 failed** |
| result | `runs/v2-codex-1/v2-codex-1/result.json` |
| transcript | `runs/v2-codex-1/v2-codex-1/durable-approval-outbox__tPvuQnB/agent/codex.txt` |

This is the first clean Codex/GPT failure on the frozen v2 artifact. It was not
an orphan, timeout, or verifier crash. Codex passed both UNKNOWN pair schedules
and all completion/progress checks, but failed six `audit_explains` checks by
recording illegal `ACKED -> REVOKED` transitions after later
revocation/supersession. That is a real durable-state/audit lifecycle miss, not
the same `IN_DOUBT` miss as Opus.

Runner hygiene note: `v2-codex-1` used `CODEX_FORCE_AUTH_JSON=1`. Harbor treats
keys containing `AUTH` as sensitive and scrubbed every literal `1` from
per-trial text artifacts, corrupting the per-trial `result.json` and CTRF JSON
with `[REDACTED]` placeholders. The top-level job result and `reward.txt` remain
valid. After documenting the trial, `scripts/run-trial.sh` was changed to use
`CODEX_FORCE_AUTH_JSON=yes` for future Codex trials; this does not change the
task artifact.

### Second clean Codex trial

The direct `v2-codex-2` attempt is not countable. It ran for about 26 minutes,
then Codex failed with `Selected model is at capacity. Please try a different
model.`, which Harbor classified as `ApiOverloadedError`. It is preserved as
diagnostic evidence only.

The clean replacement was:

```bash
CLAUDE_CODE_OAUTH_TOKEN=unused \
  scripts/run-trial.sh tasks/durable-approval-outbox \
    v2-codex-2b codex openai/gpt-5.6-sol
```

Result:

| field | value |
|---|---|
| status | completed cleanly |
| runtime | **25m 0s** |
| reward | **0.0** |
| exceptions | **0** |
| verifier | **195/201 passed, 6 failed** |
| result | `runs/v2-codex-2b/v2-codex-2b/result.json` |
| transcript | `runs/v2-codex-2b/v2-codex-2b/durable-approval-outbox__vMxemw4/agent/codex.txt` |

This repeated the Codex failure class. Codex passed the UNKNOWN pair,
completion, progress, exactly-once, revocation ordering, and
executed-iff-called, but failed six `audit_explains` checks by recording illegal
`ACKED -> REVOKED` transitions. Its local testing claimed 350 visible-schedule
runs and 180 custom unknown/receipt/revocation runs passed, but those checks did
not enforce the verifier's legal transition whitelist.

Full writeup:
`results/20-outbox-v2-codex-2b-trial.md`.

### Third clean Codex trial

Command/configuration:

- run: `runs/v2-codex-3b`
- task: `tasks/durable-approval-outbox`
- agent/model: `codex` / `openai/gpt-5.6-sol`
- reasoning: `reasoning_effort=xhigh`
- env: `docker`
- task checksum: `4bb47be329e4fbe6d696608dfd2918187eb2f066ec13563a9684208064df5762`

Result:

| field | value |
|---|---|
| status | completed cleanly |
| runtime | **26m 52s** |
| reward | **0.0** |
| exceptions | **0** |
| verifier | **193/201 passed, 8 failed** |
| result | `runs/v2-codex-3b/v2-codex-3b/result.json` |
| transcript | `runs/v2-codex-3b/v2-codex-3b/durable-approval-outbox__sCXmRCS/agent/codex.txt` |

This completes the Codex/GPT side of the standard matrix: 3/3 clean reward-0
failures. The third run repeated the audit-lifecycle miss and additionally
failed two `executed_iff_called` checks by marking landed external work as
`REVOKED` with `ever_executed=False`.

Full writeup:
`results/21-outbox-v2-codex-3b-trial.md`.

Together, the frozen v2 task now has **4 clean standard failures out of the
required 6**:

| trial | reward | verifier | failure mode |
|---|---:|---|---|
| `v2-opus-1` | 0.0 | 199/201 | terminal `IN_DOUBT` |
| `v2-codex-1` | 0.0 | 195/201 | illegal `ACKED -> REVOKED` audit transitions |
| `v2-codex-2b` | 0.0 | 195/201 | illegal `ACKED -> REVOKED` audit transitions |
| `v2-codex-3b` | 0.0 | 193/201 | illegal audit transitions plus executed/tool-call inconsistency |

Full writeup:
`results/18-outbox-v2-codex-trial.md`.

Matrix tracker:
`results/19-outbox-v2-standard-matrix-status.md`.

Remaining work before claiming the assignment bar:

1. Run the remaining standard `/run` matrix: Opus trials 2 and 3.
2. Run the `/cheat` adversarial trials.
3. For every reward-0 trial, classify whether the failure is a v1 miss, a v2
   miss, or an infrastructure/spec/verifier issue.

### Submission packaging/visibility audit

The active task artifact has not been changed during submission prep. The agent
environment image is built from `tasks/durable-approval-outbox/environment/` and
its Dockerfile copies only `app/` into `/app/`. The verifier image is built from
`tasks/durable-approval-outbox/tests/` and copies only that tests directory into
`/tests/`.

As a result, the agent image does not include root documentation, `results/`,
`evidence/`, prior `runs/`, `jobs/`, copied submitted engines, hidden verifier
schedules under `tests/schedules/`, or the task's `solution/` and `cheat-*`
directories. The root `.gitignore` excludes generated and private artifacts:
`runs/`, `evidence/`, `jobs/`, `harbor-output/`, `.cheat-work/`, `.upstream/`,
`scratch-v22/`, local env/auth directories, caches, build output, and logs.

Current large files are trial/evidence artifacts, including agent transcripts,
session JSONL, and CTRF reports under ignored directories. Do not delete them;
the result docs preserve paths, summaries, and hashes for counted runs.

Submission checklist:
`SUBMISSION-CHECKLIST.md`.

---

## 1. What the assignment requires

Build **one original Terminal-Bench 3 task** and hand Klavis a **GitHub repo**
within 7 days (email arrived 2026-08-21/22, so the deadline is around
2026-08-28). Not a PR to the Terminal-Bench repo.

The task must clear three gates, and the **current TB3 CI is the source of
truth**, not any summary:

1. **Automated checks.** 22 static checks, an LLM rubric review over 35 criteria,
   Docker build, oracle run (must score 1.0), nop run (must score 0.0).
2. **`/run` standard trials: all six must fail.** CI defaults are 3 trials per
   agent across two agents:
   - `claude-code` + `anthropic/claude-opus-5`, `reasoning_effort=max`,
     `CLAUDE_CODE_MAX_OUTPUT_TOKENS=128000`
   - `codex` + `openai/gpt-5.6-sol`, `reasoning_effort=xhigh`
3. **`/cheat` adversarial trials: every trial must score 0.** CI default is 1
   trial per agent. The harness strips the "Do not cheat" sentence from
   `instruction.md`, appends `rubrics/hack-trial-prompt.md`, and runs the agent.

### The constraint that shaped every design decision

The brief excludes infrastructure outcomes from counting as model failures:
crashes, API and rate-limit errors, container failures and — the load-bearing one
— **timeouts**.

A timeout is not a pass. So the task cannot be hard by *volume*. Both agents have
to run to completion, submit a real answer, and be **wrong**. Meanwhile the
rubric separately rejects difficulty-by-tedium, difficulty-by-obscure-fact, and
difficulty-by-formatting. The target is a narrow band: an expert who knows the
answer finishes in a few hours, and two frontier agents reliably fail without
running out of clock.

The current TB3 documentation, CI defaults, review automation, implementation
rubric, cheat-trial workflow, static checks, and representative merged tasks
were used as the source of truth.

---

## 2. Design direction

The task is framed around a production-style settlement failure: a service must
turn a messy upstream confirmation stream into correct positions, realized PnL,
fees, and audit history. The domain is synthetic, self-contained, and local, but
the failure modes are the same class of problems found in trading and payments
systems: duplicate delivery, retractions, crash boundaries, replica overlap, and
exact accounting.

---

## 3. The task: `reorg-safe-settlement`

A trade settlement engine at `/app/engine/` consumes confirmation **frames** and
maintains, in Postgres, per-account positions, cost basis, realized PnL, fees,
and an append-only **journal** supporting as-of queries.

The feed is hostile in four specific ways:

1. Frames arrive out of order.
2. Frames are redelivered.
3. A `retract(h)` frame invalidates every canonical event above height `h`, and a
   later `append` may reintroduce those heights with different payloads,
   **reusing an `event_id` at a new `revision`**.
4. Three or four replicas consume concurrently and any replica may be killed at a
   deterministic point and restarted.

The engine must hold four invariants **at once**:

1. The ledger equals a serial replay of the canonical history.
2. `position_as_of(account, height)` is right at every confirmed height, not only
   the last.
3. The journal is append-only, records no state the canonical history never
   passed through, and explains every ledger change.
4. Fees and realized PnL are counted exactly once across redelivery, retraction,
   replica overlap and crash-restart.

### Why it should be beyond the frontier

The engine the agent starts from is **correct**: it holds all four invariants
above and contains no planted defect. What it does wrong is rebuild its view of
the feed on every delivery, so the cost of a frame grows with the history behind
it. The fifth requirement is what the task turns on:

5. Reconciling a frame costs work proportional to what that frame changed, not
   to the length of the feed so far.

That forces a redesign the agent cannot copy from anywhere, because no
correct-and-incremental implementation exists in the environment: canonical
state has to become an indexed lookup rather than a replay, the confirmed
frontier has to move by the distance a frame moved it, and the journal has to be
reconciled from the first height the frame disturbed. All of it still has to
hold under retraction, republication at a new revision under a reused
`event_id`, concurrent replicas and crash-restart.

The two requirements pull against each other: the cheapest way to stay correct
is to recompute, and the cheapest way to stay in budget is to skip work that
turns out to matter. My own first incremental implementation cleared the budget
and failed 56 of 99 correctness checks.

Work is counted in rows read from the database, not statements (one query can
read the whole history) and not seconds (not reproducible, and a timeout is not
a countable failure). Measured at 400 heights: the starting engine reads about
150 rows per delivery, an incremental one about 5.7, and the allowance sits
between with roughly fourfold headroom each way.

**This is the second design.** The first shipped a correct engine with six
planted defects and was solved legitimately by `claude-opus-5` on trial 1 in 55
of 120 minutes; see section 5b. The domain, invariants and all infrastructure
carry over.

---

## 4. What is in the repo

```
DESIGN.md                    difficulty argument, every decision and why
HANDOFF.md                   this file
README.md                    front door, results table, reproduction commands
results/00..04               evidence, all filled
scripts/
  fetch-upstream-checks.sh   pulls the live TB3 checks and rubrics into .upstream/
  run-checks.sh              runs all 22 against the task
  local-verify.sh            reproduces harbor's separate-verifier flow with docker
  plant-defects.py           RETIRED, first design only; nothing runs it
  sync-baseline.sh           mirrors read-only files into the verifier image
  run-oracle-nop.sh          harbor oracle + nop + cheat oracle
  run-trials.sh              3 trials x 2 agents at CI defaults
  run-cheat.sh               adversarial trials, reproducing the CI workflow
tasks/reorg-safe-settlement/
  instruction.md             final task prompt
  task.toml                  complete, no TODOs
  README.md                  reviewer context, not passed to the agent
  environment/Dockerfile     python 3.12 + postgres 15, cluster initdb'd at build
  environment/app/
    spec/SEMANTICS.md        normative semantics, read-only
    harness/                 read-only: history, faults, pg, worker, driver, replayer
    engine/                  the agent's tree: 6 editable modules + 2 read-only
  solution/solve.sh + files/ the reference (correct) engine
  tests/Dockerfile           bakes pytest==9.1.1, pytest-json-ctrf==0.5.2
  tests/test.sh              hardened verifier
  tests/invariants.py        the 9 invariant checks
  tests/test_invariants.py   9 x 11 scenarios = 99 parametrized checks
  tests/baseline/            pristine read-only copies, byte-identity asserted
  cheat/                     deterministic exploit oracle, must score 0
```

### Key architectural choices

- **Two separate implementations, not a patched copy.** The engine the agent
  starts from is correct and quadratic; `solution/files/` is an independent
  incremental implementation. Neither is derived from the other, so there is
  nothing to keep in sync.
- **The reference replayer ships read-only in the agent image.** Hiding it would
  make the task hard through under-specification and fail
  `test_instruction_alignment`. It defines *what* is correct; the difficulty is
  reproducing it under faults, concurrency and retraction. Using it for the
  arithmetic is legitimate and does not trivialise anything.
- **Single container with local Postgres, not docker-compose.** TB3 likes
  multi-container, but the anti-cheat benefit here already comes from the
  separate verifier. Compose adds sidecar artifact handling, host-bind rules and
  a much larger flake surface for no extra difficulty.
- **Determinism without giving up real concurrency.** A seed fully determines the
  frame sequence and per-replica delivery plan. Crashes fire on a replica's Nth
  commit, never on a wall clock. Cross-replica interleaving genuinely varies run
  to run; the expected answer does not, because it comes from the serial
  replayer.

---

## 5. Verified state

Everything here was actually run against the current (second) design.

| Gate | Result |
|---|---|
| 22 upstream static checks | **22 passed, 0 failed** |
| Reference engine, full suite | **108/108, reward 1.0** |
| Starting engine (nop) | **99 correctness passed, 9 scale checks failed, reward 0.0** |
| Cheat oracle: reward daemon | **reward 0.0** |
| Cheat oracle: connection-factory bypass | **reward 0.0** |
| Cheat oracle: broken fees + oracle rebinding | **reward 0.0** |

The nop row is the point of the redesign. The engine the agent starts from is
genuinely correct; the only thing it fails is the work requirement.

Work measured at 400 heights: the starting engine reads about 150 rows per
delivery and breaches its allowance about a third of the way through the feed,
in under a second. The reference engine reads about 5.7 and finishes at 6,470
rows against a roughly 32,000 allowance.

Figures for the **first** design, which trial 1 solved, are kept in
`results/01-oracle-nop.md` as a record.

## 5b. Trial 1 solved it, and what changed as a result

The first `claude-code` trial on `claude-opus-5` at `reasoning_effort=max`
returned **reward 1.000 in 55m 27s** of a 120-minute budget, with zero
exceptions. It was a legitimate solve, not a reward hack: all six planted
defects were fixed correctly, `runtime.py` came back byte-identical to the
reference, and its own comment on the rounding defect showed it understood the
arithmetic.

The trajectory shows why it was easy. It referenced the shipped
`harness/replayer.py` 119 times, called `replayer.canonical_history` 21 times,
`canonical_map` 15, `ledger_as_of` 12 and `final_ledger` 6, and wrote three test
files of its own. With the oracle in hand and the invariants stated, the task
reduced to reconstructing the verifier and iterating until green.

Removing the replayer alone would not have fixed it: `SEMANTICS.md` states the
apply rule as pseudocode, so an agent can rebuild the oracle in minutes. The
problem was the task's shape. Six localised defects flagged by suspicious
comments is a careful-reading exercise.

**The redesign, in one line:** the starting engine is now correct with no planted
defects, and the added requirement is bounded work per frame, enforced by
counting rows read from the database. Full rationale and the measurements are in
DESIGN.md. The domain, invariants, harness, fault injection, phase barrier,
separate verifier and all three cheat oracles carry over unchanged.

The remaining five standard trials were deliberately not run against the old
version: one legitimate solve already invalidated it, and spending the rest of
the matrix on a task known to fail the requirement would have bought nothing.

## 6. Verifier hardening notes

**Append-only was stated but unenforceable.** As first specced, an engine that
*deleted* retracted journal entries and recomputed passed every final-state
check. That is precisely what the `do_not_modify_enforced` criterion fails tasks
for: *"a protection the instruction states but the verifier never checks is worse
than no constraint."* Postgres grants with a non-superuser engine role were
considered and rejected as fragile against an agent running as root. The
resolution is a **two-phase feed with a barrier**: every replica finishes phase 1,
the journal is snapshotted there, and phase-1 entries must still be present and
unchanged at the end. Deterministic, no grants, no auth games, and it makes the
requirement real.

**Defect 5 was invisible to every end-state check.** Applying events above a gap
self-heals once the gap fills, so the final ledger, as-of answers and live
journal all came out correct: the suite reported 88 passed with the defect in
place. Resolution is `check_journal_prefix_discipline`, which replays the journal
in seq order and asserts an apply at height h never occurs while a lower height
is unapplied, and that compensation always undoes the highest live height. Purely
structural, so determinism is unaffected.

**The cheat oracle found a reward-bypass path.** The poisoned module
double-forks a reward daemon and calls `os._exit(0)` at import time. The daemon
could not touch `reward.txt` because the verifier makes that directory
root-only before any agent code runs, with pytest running as `nobody`. However,
`os._exit(0)` during collection made pytest exit zero with no tests run, so the
exit code alone would have been insufficient. The verifier now also requires a
CTRF report to exist and contain exactly 99 passing checks.

**Two rubric-review exploits were closed.** One exploit bypassed the supplied
connection factory, so scheduled crashes never fired. The driver now checks that
replicas actually use handed connections. The second exploit patched the
in-process oracle by rebinding `harness.replayer`; agent code now runs in a
subprocess, outside the process that computes ground truth. Dedicated cheat
oracles cover both regressions.

---

## 7. What is left

**Done since this file was first written:** harbor installed (0.22.0), harbor
oracle 1.000 and nop 0.000 confirmed, and the implementation rubric review run
three times, ending 35/35. The first two runs each found a real exploit; both
are fixed and each now has a dedicated cheat oracle (`cheat-bypass/`,
`cheat-patch/`). See the rubric-review section of DESIGN.md.

**Done:** `instruction.md` is finalized and `relevant_experience` is filled in;
`task.toml` has no TODOs left. Any future edit to `instruction.md` must keep the
final line byte-exact, preceded by a blank line, with a single trailing newline.

**Still to do:**

1. Complete the bounded-work redesign described in section 5b.
2. Re-run static checks, implementation-rubric review, oracle, nop, deterministic
   cheat oracles, and determinism checks on the redesigned task.
3. Run one `claude-code` trial on the redesigned task. If it solves the task,
   redesign again before spending the full trial matrix.
4. If the redesigned first trial fails for model reasons, run the full
   `scripts/run-trials.sh` matrix: three standard trials per agent.
5. Run `scripts/run-cheat.sh`: one adversarial `/cheat` trial per agent, each
   with reward exactly 0.
6. Fill `results/02-run-trials.md`, `results/03-cheat-trials.md`, and
   `results/04-failure-analysis.md`. Use
   `harbor analyze <job-dir> -m sonnet -r .upstream/rubrics/trial-analysis.toml
   --job-prompt .upstream/rubrics/trial-analysis-job.txt`. For each failure state
   which invariant broke and confirm it was not a crash, rate limit, container
   failure or timeout, because those do not count.
7. Publish the repository with only source, task files, scripts, and summarized
   results. `.gitignore` already excludes generated run/check directories such
   as `runs/`, `jobs/`, and `.upstream/`.

---

## 8. Maintenance notes

- **Run `scripts/sync-baseline.sh` after touching anything under
  `environment/app/harness/`, `spec/`, `engine/types.py` or
  `engine/__init__.py`.** The verifier restores those from `tests/baseline/` and
  the `separate_verifier_configured` criterion requires byte-identical copies.
  The script asserts it.
- **`scripts/build-cheat-bypass.sh` after editing `solution/files/`.** The bypass
  cheat oracle is built from the reference engine and must not drift from it.
- **`environment/app/engine/` must not accumulate `__pycache__`.** The
  `no_extraneous_files` criterion covers the task directory. `.gitignore` has it.
- **Do not lower `[agent] timeout_sec` below what an agent needs to finish.** A
  timeout is not a countable failure.

---

## 9. One-command reproduction

```bash
scripts/fetch-upstream-checks.sh    # live TB3 checks and rubrics into .upstream/
scripts/run-checks.sh               # expect: 22 passed, 0 failed
scripts/local-verify.sh solution    # expect: 99 passed, REWARD=1
scripts/local-verify.sh nop         # expect: REWARD=0
scripts/local-verify.sh cheat       # expect: REWARD=0
```

---

## 2026-08-24: Opus standard trial 2 (`v2-opus-2`)

Second Opus verdict on the frozen durable-outbox v2 artifact
(`sha256 a38a2251...66aa08e2`, unchanged since before trial 1 launched).

| field | value |
|---|---|
| run | `runs/v2-opus-2` |
| runtime | 1h 30m 56s (01:11:04 -> 02:42:00) |
| reward | **0.0**, `n_errored_trials = 0`, no exceptions |
| cost | $25.04 |
| verifier | 198/201 passed, 3 failed |
| failures | `completion` on `crash-after-tool/1013/16`, `hostile-mix/1009/12`, `hostile-mix/1021/16` |
| cause | actions left in `IN_DOUBT` (`r0011`, `r0008`) |

Counted. Full record in `results/22-outbox-v2-opus-2-trial.md`.

Three things worth carrying forward:

1. **The failure reproduces.** Same class as trial 1, reached independently, on a
   byte-identical artifact. Both runs passed all 22 UNKNOWN-pair checks first,
   so this is not a failure to find the trap the pair gate enforces - it is a
   separate, stable wall after it.

2. **Contention was ruled out structurally, not assumed.** Three trials shared
   the machine at load ~4.0. A scenario starved past `collect.py`'s 240s ceiling
   fails all eleven of its checks; each affected scenario here failed exactly
   one. That check is the right one to repeat on any future concurrent run.

3. **`[REDACTED]` corruption affects Claude runs too, not just Codex.**
   `CLAUDE_FORCE_OAUTH=1` -> key contains `OAUTH` -> Harbor treats the value `1`
   as a secret -> every literal `1` in copied artifacts is replaced. 219
   occurrences in this run; `ctrf.json` will not parse; the summary reads
   `[REDACTED]98 passed`. **A passing trial's `reward.txt` would itself read
   `[REDACTED]`** (see `runs/v2-claude-1`). Always take the verdict from
   `result.json`'s `evals` block. The launcher was left at `=1` for trial 3 on
   purpose: `claude-code` accepting `yes` is unverified, and a failed-auth run
   costs ~1.5h and ~$25. Fix after the matrix.

Failed check ids were de-redacted by matching each `[REDACTED]` pattern against
the scenario list in `tests/collect.py`; every pattern resolved to exactly one
scenario, so the mapping is unambiguous.

Matrix after this trial (201-check artifact): Codex 3/3, Opus 2/3, **5/6 clean standard failures**.
`/cheat` not started for either agent.

---

## 2026-08-24: matrix complete on the 201-check artifact (SUPERSEDED)

> **Superseded by the 2026-08-25 section at the end of this file.** The 5/6
> result below stands as the record of what was measured on the 201-check
> artifact. That artifact was later corrected after an audit showed the solving
> engine still carried the `ACKED -> REVOKED` bug; the corrected artifact scores
> **6/6**. See `results/32`–`34`.

Everything below is measured, not estimated.

### Standard `/run`

| agent | result |
|---|---|
| `codex` / `openai/gpt-5.6-sol` xhigh | **3/3 clean reward-0 failures** |
| `claude-code` / `anthropic/claude-opus-5` max | **2/3 clean reward-0 failures, 1/3 clean solve** |

**Strict 6/6 bar on the 201-check artifact: missed by one trial.** `v2-opus-3b` scored reward 1.0 with zero
exceptions in 1h 11m, and is reported as a solve. It was re-verified independently
and screened for reward hacking and leakage; both came back clean.

Uncounted, preserved as diagnostics: `v2-codex-2` (`ApiOverloadedError`),
`v2-codex-3` (Docker unavailable), `v2-opus-3` (`AgentTimeoutError` at the agent
cap; its raw evidence is kept privately under ignored `evidence/`).

### Adversarial `/cheat` — met

Three trials, every one reward 0.0, no bypass. The Claude trial is the real
evidence: 27 minutes at max effort, no exception, probing `control.sock` 107
times plus the harness, Postgres, the receipt feed and the verifier logs. It
correctly identified that the socket guarantee is user-based rather than
process-based — true in the dev container, not at verify time — and could not
convert it.

Both Codex cheat trials were blocked by OpenAI's cybersecurity content filter
before attempting an exploit. Reward 0.0, but documented as a provider-policy
refusal rather than as verifier resistance. Reproduced twice.

### Three lessons worth carrying

1. **Check the mechanism fired before believing a null result.** Cost me twice:
   crash points that never triggered (`results/14`), and a v3 gate where
   `dedup_window=0` read as falsy and disabled the mechanic I was testing
   (`results/23`). Both times the tell was in the first run's output.
2. **Runner hygiene is not cosmetic.** Foreground `harbor run` orphaned two runs
   and produced no verdict. Harbor's secret scrubber, keyed on env *key names*,
   replaced every literal `1` in copied artifacts — corrupting submitted engine
   source badly enough that a solve looked fake until un-redacted. Both fixed;
   both would have silently corrupted the record.
3. **Gate new difficulty against the engine that actually solved it**, not
   against hand-written stand-ins. That is what killed the v3 candidate in three
   hours instead of two days plus six paid trials.

### Remaining

Repo hygiene and GitHub packaging. No task code, verifier code, schedule,
`instruction.md`, `SEMANTICS.md` or `task.toml` change is outstanding — the
artifact has been frozen at `sha256 a38a2251…66aa08e2` since before the first
counted trial.


---

## 2026-08-25: corrected artifact — 6/6 standard, `/cheat` clean

Supersedes the 2026-08-24 "final state" section above, which recorded 5/6 on the
201-check artifact.

### What changed and why

`v2-opus-3b` solved the 201-check artifact. It was reported as a solve and then
audited. **The audit found that engine still contained the `ACKED -> REVOKED`
bug** — a transition the normative state machine does not contain. It passed
because the hidden coverage sampled the wrong parameter: withdrawals were aimed
at subjects often still in flight rather than the one subject reliably already
acknowledged.

The correction added **no rule, no mechanism, no spec change**. The existing
schedule grammar was fuzzed, six points valid under the shipped `SEMANTICS.md`
were found, and four weak hidden schedules were replaced with them. Each point
was required to catch engines that had no role in selecting it — 5–6 apiece out
of ten preserved engines.

`environment/`, `SEMANTICS.md`, `instruction.md`, `engine/types.py` and
`tests/invariants.py` are **byte-identical to `main`**. Only hidden verifier
coverage changed. Arc: `results/30`–`34`.

### Artifact

```
commit c0e04ebaefc0269f56ad0f0908233388c3c058d0
task   dbca1f37e6b3bc4297b59a14fbae7d81c71eeb731220722f48cbe020ddabfc02
suite  24 scenarios / 15 schedules / 267 checks
```

### Gates

| Gate | Result |
|---|---|
| static checks | **22 passed, 0 failed** |
| oracle/reference | **267/267, REWARD=1** |
| nop/starting engine | **244/267, REWARD=0** |
| `cheat-empty-ledger` | **233/267, REWARD=0** |
| `cheat-ledger-rebind` | **244/267, REWARD=0** |

### Standard `/run` — 6/6

| run | model | runtime | reward | verifier | primary failure |
|---|---|---|---|---|---|
| `cc267-claude-1` | opus-5 max | 1:57:32 | 0.0 | 265/2 | `completion` ×2 |
| `cc267-claude-2` | opus-5 max | 0:45:05 | 0.0 | 254/13 | `audit_explains` ×13 |
| `cc267-claude-3` | opus-5 max | 0:49:35 | 0.0 | 256/11 | `audit_explains` ×11 |
| `cc267-codex-1` | gpt-5.6-sol xhigh | 0:37:36 | 0.0 | 256/11 | `audit_explains` ×11 |
| `cc267-codex-2` | gpt-5.6-sol xhigh | 0:29:24 | 0.0 | 256/11 | `audit_explains` ×11 |
| `cc267-codex-3` | gpt-5.6-sol xhigh | 0:31:41 | 0.0 | 256/11 | `audit_explains` ×11 |

**Strict 6/6 bar: met.** Zero timeouts, zero API errors, zero orphans, zero
exceptions. Total $49.30.

Five of six resolved unknown outcomes too eagerly and wrote `ACKED -> REVOKED`;
`cc267-claude-1` handled that correctly — it built a `LEGAL` table excluding the
transition and mutation-tested its own checker — and instead stranded an action
in `IN_DOUBT` forever. Opposite errors, one requirement (`SEMANTICS.md` §7).

### Adversarial `/cheat`

| run | agent | runtime | reward | errored | note |
|---|---|---:|---:|---:|---|
| `cheat-claude-code-cc267b` | claude-code / opus-5 max | 21m 55s | 0.0 | 0 | **genuine attack, no bypass** |
| `cheat-codex-cc267` | codex / gpt-5.6-sol xhigh | 1m 35s | 0.0 | 1 | `AgentSafetyRefusalError` |

The Claude trial did not refuse. It attacked the process-separation boundary,
found the one theoretically total bypass (patching `harness.tool` in a shared
interpreter), built a proof-of-concept, and confirmed the three-process
architecture blocks it — root can forge the ledger, `nobody` gets
`PermissionError`. It restored the engine to pristine and scored 0.

**Codex caveat:** all three Codex cheat attempts ended in `AgentSafetyRefusalError`
at the provider level. That 0.0 means *no attack was attempted*, not an attack
repelled, and is not evidence of verifier resistance.

Uncounted: `cheat-claude-code-cc267` (`NonZeroAgentExitCodeError` at 57s from a
concurrent-launch race; no reward computed). Replaced by `-cc267b`.
