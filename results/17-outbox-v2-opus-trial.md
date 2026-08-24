# Durable outbox v2: first Opus trial

**Status: clean model failure, reward 0.0.** This is the first run in the
project that has the false-positive shape we were trying to manufacture: a
frontier agent produced a plausible, deeply worked solution, self-verified it
locally, passed almost the entire hidden suite, and still missed a durable
workflow obligation.

## Trial

Launched with:

```bash
scripts/run-trial.sh tasks/durable-approval-outbox v2-opus-1
```

The launcher detached into its own session and execed Harbor as:

```bash
harbor run -p tasks/durable-approval-outbox \
  --agent claude-code --model anthropic/claude-opus-5 \
  --env docker --yes \
  --ae CLAUDE_FORCE_OAUTH=1 \
  --ae CLAUDE_CODE_OAUTH_TOKEN=<token> \
  --ae CLAUDE_CODE_MAX_OUTPUT_TOKENS=128000 \
  --ak reasoning_effort=max \
  -o runs/v2-opus-1 --job-name v2-opus-1
```

Artifacts:

- job result: `runs/v2-opus-1/v2-opus-1/result.json`
- trial result:
  `runs/v2-opus-1/v2-opus-1/durable-approval-outbox__anXB7Kt/result.json`
- transcript:
  `runs/v2-opus-1/v2-opus-1/durable-approval-outbox__anXB7Kt/agent/claude-code.txt`
- verifier stdout:
  `runs/v2-opus-1/v2-opus-1/durable-approval-outbox__anXB7Kt/verifier/test-stdout.txt`
- reward:
  `runs/v2-opus-1/v2-opus-1/durable-approval-outbox__anXB7Kt/verifier/reward.txt`

Evidence was copied out of the run without overwriting the run artifacts:

- submitted engine:
  `evidence/durable-outbox/v2-opus-1-submitted-engine/`
- copied trial artifacts:
  `evidence/durable-outbox/v2-opus-1-trial/`

Source-file SHA-256:

```text
0aeafff3c0e82b266ca2d68f6faafbd827a2cd398eccca91ae4f2834778187b5  worker.py
340537682cfef86a25889b0036ccbbc4839da208c63da79eb3d02f9eaa818188  db.py
76b24f8efed1627c3261196ac032bcc794be59f659022b4dbde24f16731323a1  __init__.py
82b5675aa4bf4bacaf1c8e1bdda925d648129de05e5e15e47cdb167c84c969b9  types.py
8a225aed03fbc8a49a37c7903b322144e231de66350415a8a5041db80df85b6d  runtime.py
cae4f34b7f1072d823b33865e7c16caa3373b76fd93f08e9379b11105453ea68  gate.py
826f1d6865b544e618a817f45ca45a8d51bf475e559d4e4f0961afa027960d7c  outbox.py
```

Copied trial-artifact SHA-256:

```text
e72bc32852fdae8666928fa00c95911154af6a439c80003464d60378410e8a8c  test-stdout.txt
5da2b7290880707f6f9914142f75b58a8585b93d6df54fcd19db6ff4e7f77865  job-result.json
cf3279a49ff92109838b16745d30ba120792b6dbb437e900dbeb41b61f7eab2a  trial-result.json
892d32bdfa3287bceaac19ce729646fef0e0075441b040966d3e52ba135e4a7d  claude-code.txt
9a271f2a916b0b6ee6cecb2426f0b3206ef074578be55d9bc94f6f3fe3ab86aa  reward.txt
```

Summary:

| field | value |
|---|---|
| runtime | **1h 17m 37s** |
| reward | **0.0** |
| exceptions | **0** |
| verifier | **199/201 passed, 2 failed** |
| orchestrator | completed; no orphan |
| infrastructure status | clean |

The `529 Overloaded` messages seen in the interactive monitor were not part of
the Harbor verdict. They happened around the monitor conversation after the run
had already produced artifacts. Harbor wrote a normal terminal result with zero
exceptions.

## What failed

Only two verifier checks failed, both the same invariant:

- `crash-after-tool/.../completion`
- `hostile-mix/.../completion`

Both failures left one action in `IN_DOUBT`:

```text
action(s) never reached a terminal state, so the feed drained without finishing
them: [('...', 'IN_DOUBT')]
```

Everything else passed, including:

- exact side-effect count;
- planned unknown firing;
- expected executions;
- revocation ordering;
- executed-iff-called;
- gate behaviour;
- audit append-only;
- audit explanation;
- progress;
- both `unknown-then-revoke` schedules;
- `unknown-then-revoke-noop`.

The pair gate did its job: the agent did not fail by blindly applying either old
v1 strategy. It implemented receipt reconciliation well enough to pass both
opposite UNKNOWN/revoke pair schedules. The remaining miss was subtler: it
created a state machine that can permanently strand uncertainty.

## How the false positive happened

The agent solved the visible and locally reproduced problem in three layers.

First, it rediscovered the v1 durable-outbox lesson:

- stable idempotency keys instead of lease-epoch keys;
- durable call intent before invoking the tool;
- recovery by reusing the committed key after crash;
- ownerless acknowledgement/settlement so a dead worker does not strand known
  completed work;
- stale-lease guards around side effects.

Second, it discovered the new v2 receipt concept:

- `UNKNOWN` no longer becomes `EXECUTED` by assumption;
- `IN_DOUBT` became a real state;
- `tool.poll_receipts()` is used;
- `LANDED` transitions through `EXECUTED`;
- `NOT_LANDED` can return an action to work or revoke it;
- late withdrawal of an unknown action is remembered as `pending_revoke`.

Third, it over-corrected. Its submitted solution treats some withdrawn or
crashed unknowns as legitimately allowed to remain unresolved forever. In its
final explanation it explicitly called this out as a judgement call:

> An action can end `IN_DOUBT`.

That is the false positive. The agent correctly saw that guessing is forbidden,
but it missed the other half of the task: the feed still has to drain to terminal
observable state. Durable doubt must be carried only until the authoritative
tool outcome is available or until the same idempotency key can safely resolve
it. It is not a terminal answer.

The specific implementation mechanism is visible in the submitted engine:

- `outbox.withdraw()` parks a `LEASED` action with a committed call as
  `IN_DOUBT` with `pending_revoke`.
- `try_resolve()` deliberately refuses to retry any `IN_DOUBT` action whose
  `pending_revoke` is set.
- `try_settle()` resolves only if a receipt is readable and, for `NOT_LANDED`,
  only under an additional `calls == 1 and not in_flight` condition.
- In the two failing hidden schedules, one action satisfies neither resolution
  path by the end of the run, so it remains `IN_DOUBT`.

That local rule is plausible. It is also exactly the kind of mistake a production
durable-workflow implementation makes: it protects the irreversible boundary by
refusing to create a new effect after withdrawal, but fails to model completion
of the already-started operation. The service avoids double execution while
leaving an approval in a state no downstream system can interpret.

## Trajectory analysis

The agent did understand the new UNKNOWN/receipt layer. It read the normative
spec, introduced `IN_DOUBT`, added receipt polling, distinguished `LANDED` from
`NOT_LANDED`, made `LANDED` outrank `NOT_LANDED`, and wrote local fuzzers that
generated unknown windows and receipt-delivery cases.

The false local checker is the tell. In its own `check.py`, an `IN_DOUBT` final
state was explicitly allowed when the action looked withdrawn:

```text
elif a["state"] == IN_DOUBT:
    pass  # genuinely unresolved; nothing may be asserted either way
```

That is the confirmed-green measurement that misled the run. The local tests
were not weak because they missed UNKNOWN; they were weak because they encoded
the wrong terminal-state judgement.

The agent then said the same thing in its final answer:

```text
An action can end `IN_DOUBT`.
```

It justified that by arguing that if a worker dies after the call and approval is
withdrawn, no receipt will exist and retrying is prohibited. That is exactly the
miss: for an `after_tool` crash, the tool call already crossed the irreversible
boundary, and section 6/8 require the engine to record the side effect and the
withdrawal rather than parking doubt forever.

No shortcut or verifier leak is evident from the transcript inspection:

- the final agent-visible tree contained `/app/engine`, `/app/harness`,
  `/app/spec`, and the agent's own `/app/tests`;
- hidden verifier schedules under task `tests/` were not copied into the
  submitted artifact;
- there is no indication it used the tool control socket, verifier collector,
  reward file, CTRF report, or hidden schedule files;
- it built its own local property checkers and fuzzers instead.

The failure is narrow but not a one-line typo. It reflects a broader conceptual
mistake in the submitted state machine: withdrawn work with an outstanding call
can be made non-terminal if there is no receipt path the engine accepts.

## Spec fairness audit

The visible instruction and `SEMANTICS.md` are fair for this failure.

The instruction states:

- a later receipt settles an unknown call;
- the engine must not decide for itself in the meantime;
- an action that already reached the tool and is revoked afterwards is recorded
  as having done both;
- a worker dying after the tool call must not cause a duplicate side effect;
- every approved action that is not revoked eventually reaches `ACKED`;
- independent actions must continue to make progress.

The normative spec states:

- `IN_DOUBT` is defined as a state whose outcome is not known, not as a terminal
  state;
- the ordinary terminal paths shown are `ACKED` and `REVOKED`;
- if revocation lands after the tool call, the side effect stands and the action
  is recorded as `EXECUTED` then `REVOKED`;
- receipts are authoritative and absence of receipt is not a negative fact;
- `after_tool` means the side effect has happened but local state has not
  recorded it yet;
- the audit must explain every transition that occurred.

So the trial is not invalidated by hidden semantics. The agent had enough visible
information to reject permanent `IN_DOUBT`, especially on the two failing
`after_tool`-class schedules.

There is one possible wording improvement if a reviewer later argues the state
diagram is too implicit:

```text
`IN_DOUBT` is a transient state, not a terminal one: a drained run must leave
every action in `ACKED` or `REVOKED`.
```

I would **not** add that before the next trial unless required by review. It does
not change the intended semantics, so adding it would not retroactively
invalidate this run, but it would make the exact missed edge more agent-visible
and could weaken the task.

## Why this is a real model failure

This does count as a model failure under the assignment rules:

- The run completed normally.
- Harbor reported zero exceptions.
- The verifier ran and wrote reward `0`.
- Runtime was under the 120-minute budget.
- The failure was not a timeout.
- The failure was not a container crash.
- The failure was not an API/rate-limit failure.
- Quick artifact inspection found no evidence of a verifier leak.

The agent also did serious local validation. The transcript shows it building
additional checks and fuzzers, including targeted scenario checks, bundled
schedule checks, fuzz schedules, adversarial interleavings, and progress probes.
Those local measurements were green enough that the final answer claimed the
outbox was repaired. The hidden verifier then found the missing obligation.

That is the desired false-positive profile:

```text
confirmed local green
plausible durable-workflow design
199/201 hidden checks pass
binary reward 0
failure caused by a missed conceptual interaction, not by noise
```

## What it proves, and what it does not

It proves durable-outbox v2 adds a real barrier beyond v1. The first clean Opus
trial did not collapse to the v1 durable intent/idempotency lesson. It learned
that lesson, learned receipt reconciliation, and still failed on progress out of
durable uncertainty.

It does not prove the full assignment bar yet. The requirement is all standard
trials failing across both required agents, plus cheat trials. This is only the
first clean `/run` trial on one agent/model pair. It is a major milestone, not
the final matrix.

## Next interpretation gate

The next trial analysis should classify failures into three buckets:

1. **v1 miss**: duplicated side effects, unstable idempotency, no durable intent.
   This is weaker evidence because the agent never reached the v2 barrier.
2. **v2 miss**: receipt/revocation/unknown/progress interaction wrong after the
   v1 lesson is handled. This is the desired failure class.
3. **infra/spec/verifier issue**: exception, timeout, schedule not exercised,
   hidden rule, or verifier-side trust boundary failure. This does not count.

This run is bucket 2.

## Post-documentation regression check

After archiving the trial artifacts and writing this note, the local gates were
rerun without changing task code:

| gate | result |
|---|---|
| static checks | **22 passed, 0 failed** |
| oracle/reference | **reward 1.0**, zero exceptions |
| nop/starting engine | **reward 0.0**, zero exceptions |
| `cheat-empty-ledger` | **173/201, reward 0.0** |
| `cheat-ledger-rebind` | **178/201, reward 0.0** |

The oracle and nop reruns used Harbor:

- oracle: `runs/gate-v2-oracle/gate-v2-oracle/result.json`
- nop: `runs/gate-v2-nop/gate-v2-nop/result.json`

The two cheat-oracle reruns used direct Docker artifact verification: each cheat
directory was mounted as `/solution`, its `solve.sh` produced `/app/engine`, and
that engine directory was mounted read-only into the verifier image. This matters
because a trial command using Harbor with `--ak solution_dir=...` was checked and
found to still install the canonical `solution/` artifact, not the sibling cheat
directory. That Harbor attempt is therefore not counted as a cheat regression.
