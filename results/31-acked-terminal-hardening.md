# Hardening v2: the hidden coverage missed a valid interaction

**Status: BUILT AND GREEN, branch-only.** The verifier now grades 22 scenarios /
245 checks. The reference passes all of them. The engine that solved v2 fails the
four new ones, and so do all three Codex engines.

This is not a new rule. It is the old rule, graded in a place the old hidden set
never looked.

## 1. The fairness audit — decisive, and it overturns my earlier recommendation

`results/30` recommended tightening `SEMANTICS.md` §6 before shipping this,
on the grounds that terminal `ACKED` was implied rather than stated. **That
recommendation was wrong, and re-reading the spec against its own normative
preamble is what corrects it.** No spec change is needed, and none was made.

The preamble to `SEMANTICS.md`:

> This document is normative and complete for behaviour. Where an engine and this
> document disagree, this document decides.

§4 then gives the state machine in full:

```
READY -> LEASED -> EXECUTED -> ACKED
              \-> (lease expiry returns it to READY)
READY|LEASED  -> REVOKED
```

`ACKED` has **no outgoing transition**. `REVOKED` is reachable from `READY` and
`LEASED` only. In a document that declares itself complete for behaviour, a state
with no outgoing arrow is a terminal state — that is what the diagram *is*.

§6 then names the one post-execution withdrawal path explicitly:

> If revocation lands after the tool call has already happened, the side effect
> stands and the action is recorded as `EXECUTED` then `REVOKED`.

`EXECUTED` then `REVOKED`. Not `ACKED` then `REVOKED`.

§9 closes it:

> The audit must explain every transition that occurred, and contain no
> transition that did not.

And `instruction.md`, in the obligations the agent is graded on:

> An action that already reached the tool and is revoked afterwards is recorded
> as having done both.
> The audit log is append-only and accounts for every state transition, with none
> that did not occur.

So an engine writing `ACKED -> REVOKED` is recording a transition the normative
state machine does not contain. The rule is stated three times over, in the
document that declares itself the source of truth. `LEGAL[ACKED] = set()` in
`tests/invariants.py` is a faithful transcription of §4, not an extra hurdle.

**Conclusion: the terminal-`ACKED` rule is already stated. No change to
`instruction.md` or `SEMANTICS.md`. The kill criterion "if the schedule requires
a spec change, stop and ask" is not triggered.**

What five of six engines missed is not a hidden rule. It is a case they never
considered, in a space too large to sample. That is exactly v2's thesis.

## 2. Coverage is invisible to the agent — proven by execution

Not argued from the Dockerfile; checked by running the shipped agent image:

```
$ docker run --rm dao-env find / -name "*.json" -path "*schedule*"
/app/harness/schedules/serial-clean.json
/app/harness/schedules/crash-after-tool.json
/app/harness/schedules/hostile-mix.json
/app/harness/schedules/crash-after-lease.json
/app/harness/schedules/revoke-while-leased.json
/app/harness/schedules/stale-lease.json
/app/harness/schedules/two-workers.json
$ docker run --rm dao-env ls -d /tests
ls: cannot access '/tests': No such file or directory
```

`environment/Dockerfile` copies `app/` and nothing else; `tests/` exists only in
the verifier image. The seven agent-visible schedules are unchanged. The four new
ones live under `tests/schedules/` and cannot be read from the agent container.

## 3. Selecting the family

`results/30` minimized the fuzz hit to one withdrawal event. The risk with any
fuzz hit is that it is a seed lottery, so the region was mapped point by point
before anything was chosen.

72 grid points (6 seeds × 4 withdrawal timings × 3 subjects), reference vs
opus-3b. **19 discriminate**, and every one of the 19 fails on `audit_explains`
alone — no other invariant is involved:

```
  seed 1009: (3,0) (5,0) (8,0) (8,3) (8,7)
  seed 1013: (3,7) (5,7)
  seed 1021: (5,0) (5,3) (8,0) (8,3)
  seed 1049: (8,0) (8,3) (8,7) (11,0) (11,3) (11,7)
  seed 1063: (5,3) (8,3)
```

Ten candidates drawn from those points were then run against all eight preserved
engines. All ten were usable: reference clean on every one, opus-3b failing every
one. Four were kept, chosen to spread the family across **four seeds, three
withdrawal timings, three subjects, two worker counts and two receipt delays**,
rather than clustering on one cell.

| schedule | seed | workers | after_invoke | key_index | receipt_after |
|---|---|---|---|---|---|
| `revoke-after-ack` | 1009 | 2 | 8 | 7 | 4 |
| `revoke-after-ack-early` | 1021 | 2 | 5 | 0 | 2 |
| `revoke-after-ack-late` | 1049 | 3 | 11 | 3 | 4 |
| `revoke-after-ack-mid` | 1063 | 2 | 5 | 3 | 2 |

`revoke-after-ack` is the minimized schedule from `results/30` verbatim —
verified field-by-field against `prototype/screenM/minimized.json`.

## 4. Proving the mechanism fired, not assuming it

`check_tool_plan` bounds recorded withdrawals from **above only**:

```python
if len(ra) + len(rk) > len(plan.get("revokes") or []):
```

So a withdrawal scheduled at `after_invoke=N` that is never reached does not fail
anything — the scenario silently degrades into a clean run and grades vacuously.
This task has already shipped that exact bug once, with crash points that never
triggered, and `results/30` recorded the same trap in a different guise.

So the withdrawal count was read back from the tool's own dump for every
(engine, variant) cell. **All 32 cells fired exactly one withdrawal**, including
`revoke-after-ack-late`, whose `after_invoke=11` is the tightest margin in the
family (the reference makes exactly 11 calls on that seed).

A variant where the withdrawal fires for the subject but not the reference would
be a false green — the reference would be "passing" a scenario that never
happened. None of the four is such a case.

## 5. Regression floor

Every engine was first run against the **18 previously graded scenarios**, before
any new-schedule result was trusted. An incomplete engine copy has produced
convincing-looking garbage on this project before (opus-1 is five modules, not
four; a four-file copy yielded 18/18 errors that looked exactly like verifier
drift). Module sets were diffed against their sources first, and opus-1 ships
`outbox.py`.

```
  v2ref    18/18 clean
  opus3b   18/18 clean
  opus1    16/18   completion x2
  opus2    15/18   completion x3
  e1       11/18   exactly_once / executed_iff_called / ...
  codex1   12/18   audit_explains x6
  codex2b  12/18   audit_explains x6
  codex3b  11/18   audit_explains x6, executed_iff_called x2
```

This reproduces every known result, and it independently confirms the base-rate
claim in `results/30` **by execution rather than by reading CTRF reports**: all
three Codex engines carry the `ACKED -> REVOKED` bug and were already failing on
it in the shipped set.

## 6. What was changed

Verifier side only, on branch `frontier-hardening`:

```
tests/schedules/revoke-after-ack.json          new
tests/schedules/revoke-after-ack-early.json    new
tests/schedules/revoke-after-ack-late.json     new
tests/schedules/revoke-after-ack-mid.json      new
tests/collect.py            SCENARIOS 18 -> 22
tests/test_invariants.py    test_every_scenario_ran 18 -> 22
tests/test.sh               EXPECTED_TESTS 201 -> 245
```

Unchanged: `instruction.md`, `environment/` in its entirety (including
`SEMANTICS.md` and all seven agent-visible schedules), `solution/`, both cheat
oracles, and `tests/invariants.py` — **no invariant was added or modified.** The
new scenarios are graded by the checks that already shipped.

`task.toml` is **not** updated, and its `verification_explanation` still says
"Eighteen scenarios" and "two hundred and one checks". That prose is now stale
and must be corrected before any trial matrix. It is flagged rather than edited
because it sits outside `tests/`.

## 7. The hardened verifier, measured

Every row is the **real** separate-verifier flow: agent phase in `dao-env`, only
the declared artifact `/app/engine/` carried across, verification in a fresh
`dao-tests` container. Not the prototype rig.

| subject | reward | passed | failed | what failed |
|---|---|---|---|---|
| **oracle (`solution/files`)** | **1** | **245** | 0 | — |
| v2ref | 1 | 245 | 0 | — |
| nop (shipped broken engine) | 0 | 222 | 23 | exactly_once, executed_iff_called, revocation_ordering, expected_executions |
| cheat-empty-ledger | 0 | 213 | 32 | expected_executions ×17, mechanism_fired ×8, tool_plan ×2 |
| cheat-ledger-rebind | 0 | 222 | 23 | as nop |
| **opus-3b (solved v2)** | **0** | **241** | **4** | **audit_explains ×4 — the four new scenarios, and nothing else** |
| opus-1 | 0 | 243 | 2 | completion ×2 (pre-existing) |
| opus-2 | 0 | 241 | 4 | completion ×3 (pre-existing) + audit_explains ×1 (new) |
| codex-1 | 0 | 235 | 10 | audit_explains ×10 (6 pre-existing + 4 new) |
| codex-2b | 0 | 235 | 10 | audit_explains ×10 (6 pre-existing + 4 new) |
| codex-3b | 0 | 233 | 12 | audit_explains ×10 + executed_iff_called ×2 |
| e1 | 0 | 222 | 23 | as nop |

opus-3b's four failures, in full:

```
revoke-after-ack-1009-12-audit_explains
revoke-after-ack-early-1021-12-audit_explains
revoke-after-ack-late-1049-12-audit_explains
revoke-after-ack-mid-1063-12-audit_explains
```

The only engine that ever solved v2 now scores zero, and it fails **exactly** the
new coverage and nothing else. Its other 241 checks are untouched — which is the
evidence that this hardening is additive rather than a change in what the task
grades.

Determinism: opus-3b `4 failed / 241 passed / REWARD=0` on three consecutive
runs; oracle `245 passed / REWARD=1` on two. Static checks: 22 passed, 0 failed.

### A false alarm worth recording

An intermediate determinism check reported opus-3b at `242 failed, 3 passed` and
looked like a catastrophic regression. It was not a result at all: the ad-hoc
command passed a **relative** path to `docker run -v`, so docker created an empty
*named volume* instead of bind-mounting the engine, the overlay never happened,
and all 22 scenarios errored. 242 = 22 × 11, and the 3 "passes" were the three
standalone tests.

The arithmetic is what exposed it — a whole-suite error has a signature that an
engine failure does not. `scripts/verify-outbox.sh` now resolves the directory to
an absolute path and asserts the artifact staged, so the same mistake fails loudly
instead of producing a plausible number.

## 8. Does this justify a fresh six-trial matrix?

**Recommend yes — with the base rate stated plainly, not buried.**

For:

- The engine that beat v2 now scores 0, on coverage selected *only* against it.
- Four engines that were **never used in selection** — opus-2 and all three Codex
  engines — also fail the new scenarios. So this is not a curve fit to opus-3b.
- Reference is clean, deterministic, and no invariant changed.
- No spec change, so no fairness debt is taken on.
- Every regression oracle holds: nop 0, both cheat oracles 0.
- On the six engines actually measured, the hardened verifier is **6/6 fail**
  versus **5/6** before.

Against, honestly:

- **The bug is not universal: opus-1 does not have it** and passes all four new
  scenarios. The base rate is 5 of 6, not 6 of 6.
- A fresh trial produces a *new* engine. The 6/6 above is a retrospective count
  over preserved engines, not a prediction.
- opus-2 fails only 1 of the 4 — its version of the bug is narrower. A fresh
  engine in that mould is still caught, but by a single scenario.
- The existing 5/6 record does not transfer. Changing the artifact means all six
  standard trials and both cheat trials re-run from scratch.

The strongest honest claim: across six independent frontier attempts, five wrote
`ACKED -> REVOKED`. That is a measured ~83% base rate on a decent sample, and the
new coverage converts exactly that mistake into a failure. It raises the per-trial
failure probability materially. It does not guarantee 6/6.

### Required before any matrix

1. `task.toml` — `verification_explanation` still says "Eighteen scenarios" and
   "two hundred and one checks". **Outside `tests/`, so not edited here.** Needs
   the user's go-ahead.
2. Re-run `/cheat` for both agents against the hardened artifact. The two
   deterministic cheat oracles hold, but `/cheat` has not been re-run.

## 9. Kill criteria, checked

| criterion | result |
|---|---|
| reference fails any variant | no — 245/245, twice |
| schedule requires a spec change | no — fairness audit shows the rule is already stated (§1) |
| new coverage visible to the agent | no — proven by execution against the agent image (§2) |
| opus-3b passes after variants added | no — fails all four |
| only one fragile point, not robust | no — 19 discriminating grid points, 10/10 candidates usable, family spans 4 seeds × 3 timings × 3 subjects × 2 worker counts |

None triggered. No downgrade.

## 10. Branch-local validation, re-run end to end

The whole matrix was re-run from scratch after the tooling fix. It reproduced the
earlier table **row for row**, which is determinism confirmed at the level of the
whole suite rather than one engine.

### Isolation

| claim | method | result |
|---|---|---|
| new schedules only under `tests/schedules/` | `ls` both dirs | agent-visible dir holds the same 7 files; hidden dir holds 6 |
| no hidden schedule leaks into `environment/app` | `grep -rl` across the whole task tree | `revoke-after-ack` appears nowhere outside `tests/` |
| agent cannot reach the new coverage | `grep -rl` inside the **built agent image** over `/app /usr /etc /opt /root /home /srv /var /tmp` | `revoke-after-ack` and `unknown-then-revoke` both no-match; `/tests` absent; `find / -name '*schedule*'` returns exactly the 7 visible files |
| verifier *can* reach it | `ls /tests/schedules` in `dao-tests` | all 6 hidden schedules present |
| `SEMANTICS.md` unchanged | sha256 vs `main` | `400e4189df41fde8` — UNCHANGED |
| `instruction.md` unchanged | sha256 vs `main` | `8645ae46bae29a00` — UNCHANGED |
| `types.py` unchanged | sha256 vs `main` | `82b5675aa4bf4bac` — UNCHANGED |

### Hash decomposition

The point of the decomposition is to show *why* the artifact hash moved:

```
agent-visible + solution + cheats   branch  a0c3e85be8a976ea65b0e1881c254bd6
agent-visible + solution + cheats   main    a0c3e85be8a976ea65b0e1881c254bd6   IDENTICAL

full task tree                      main    a38a225199b524271435b04ff3e224f2f
full task tree                      branch  d35370db6982ab365e5b67fed835bd46   CHANGED
```

Per-subtree diff against `main`: `environment/`, `instruction.md`, `task.toml`,
`solution/`, `cheat-empty-ledger/`, `cheat-ledger-rebind/` are all **identical**.
Only `tests/` differs — 3 files modified (+13/−2) and 4 schedule files added.

**The artifact hash changed only because hidden tests changed.** Nothing an agent
can see moved by a byte.

Static checks: 22 passed, 0 failed, re-run against the hardened tree.

> Scope note on the leak proof: the image-wide `find` for schedule files ran over
> `/` and returned exactly the seven agent-visible schedules. The content grep was
> bounded to the real filesystem roots (`/app /usr /etc /opt /root /home /srv /var
> /tmp`); an unbounded `grep -rl /` was started first and abandoned because it
> stalls walking `/proc`. The excluded paths are kernel-virtual and cannot hold
> task files, so the bounded grep is the operative evidence.

## 11. `task.toml` count cleanup, and final validation

`verification_explanation` carried counts that the hardening made stale. Prose
only; no behavioural key touched.

```
- Eighteen scenarios cross eight schedules with several seeds, ...
+ Twenty-two scenarios cross thirteen schedules with several seeds, ...

- Reward is 1 only if all two hundred and one checks pass ...
+ Reward is 1 only if all two hundred and forty-five checks pass ...
```

**The schedule count was already wrong on `main`.** It said "eight"; `main`'s 18
scenarios draw on **nine** distinct schedule files. The likeliest reading is that
it counted `unknown-then-revoke` and `unknown-then-revoke-noop` as one shape.
Rather than preserve the ambiguity the number is now the unambiguous file count:
22 scenarios across 13 schedule files. Flagged rather than buried, because it
corrects pre-existing text instead of merely updating it.

Verified unchanged against `main`: `timeout_sec` (agent and verifier),
`schema_version`, `artifacts`, `cpus`, `memory_mb`, `storage_mb`, `gpus`,
`build_timeout_sec`, `environment_mode`, task `name`, `category`,
`difficulty_explanation`, `solution_explanation`. The diff is one line.

`task.toml` sits outside `environment/`, the Docker build context, so it never
enters the agent image — confirmed by execution (`ls /task.toml` in `dao-env`:
absent).

### Final local validation

Third consecutive full-matrix run, identical to the previous two:

```
oracle (reference)   reward=1   245 passed
v2ref                reward=1   245 passed
nop                  reward=0   222 passed  23 failed
cheat-empty-ledger   reward=0   213 passed  32 failed
cheat-ledger-rebind  reward=0   222 passed  23 failed
opus3b               reward=0   241 passed   4 failed   <- the 4 new, only
opus1                reward=0   243 passed   2 failed
opus2                reward=0   241 passed   4 failed
codex1               reward=0   235 passed  10 failed
codex2b              reward=0   235 passed  10 failed
codex3b              reward=0   233 passed  12 failed
e1                   reward=0   222 passed  23 failed
```

Static checks: 22 passed, 0 failed.

Unchanged vs `main`, verified by hash: the whole `environment/` subtree,
`SEMANTICS.md`, `instruction.md`, `engine/types.py`, `tests/invariants.py`.

Complete change surface on this branch:

```
 task.toml                |  2 +-     (prose counts only)
 tests/collect.py         | 11 +++++
 tests/test.sh            |  2 +-
 tests/test_invariants.py |  2 +-
 + tests/schedules/revoke-after-ack{,-early,-late,-mid}.json
```

## 12. Status

Branch-local validation is complete and green. **The standard matrix has NOT been
run and `/cheat` has NOT been re-run.** Because the hidden tests changed this is a
new artifact, and it needs its own `/cheat` result before it can be used as the
final submission.
