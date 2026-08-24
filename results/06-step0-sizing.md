# Step 0: the sizing measurement that killed design 3 before it was built

Design 3 (`reachable-ledger-set`) was selected by running 15 candidate ideas
through the TB3 proposal rubric plus an adversarial solve simulation, rather than
by building first. It was judged the strongest option that fits the deadline, at
0.15–0.25 probability of being solved by `claude-opus-5` in two hours.

Before any TB3 packaging work, the plan required measuring four things. **Two of
them failed, so the design was abandoned after about thirty minutes of
measurement instead of a day of building plus a 40-minute trial.** That is the
process correction this project needed: designs 1 and 2 were each built first and
judged later, by a trial.

## The idea

Ship a fully specified settlement protocol as readable source: W interchangeable
workers draining K orders against an optimistic-concurrency store, lease-based
ownership with a monotonically increasing epoch, an append-only effect log with a
bounded dedup window, and crash-and-restart at any step. Deterministic
`initial()` / `enabled(s)` / `step(s, tid)` are given, so there is no ambiguity
about what an execution is.

The agent must emit **the exact set of terminal observables reachable under a
stated bound** — bidirectionally exact, so a missing entry fails and a spurious
entry fails.

The appeal was that completeness of a set is not testable without already knowing
the set, so there is nothing to iterate against. That part still holds.

## What was measured

Prototype in `prototype/` (`proto.py`, `scale.py`, `sweep.py`).

### 1. Does the sound quotient stay enumerable? PASS

| W | K | E | sound states | observables | enumeration |
|---|---|---|---|---|---|
| 4 | 4 | 5 | 31,703 | 501 | 0.2s |
| 5 | 4 | 6 | 281,375 | 1,045 | 3.2s |
| 6 | 5 | 6 | 1,579,366 | 4,051 | **24.5s** |

Comfortably enumerable in plain Python. Good for the oracle.

### 2. Does random sampling miss reachable observables? PASS

At W=6, K=5, E=6 (4,051 true observables):

| rollouts | found |
|---|---|
| 100 | 62 |
| 1,000 | 345 |
| 10,000 | 1,316 |
| 100,000 | 3,039 |
| 200,000 | 3,522 — **529 missed** |

2,625 of 4,051 observables are reachable by exactly one terminal state. The
sampling gap is real.

### 3. Is the raw space beyond unreduced enumeration? FAIL

Target was ≥10¹⁰. Measured by computing true orbit sizes rather than assuming the
`W!` bound:

| W | sound | mean orbit | raw estimate |
|---|---|---|---|
| 6 | 1,579,366 | 59.4 | 9.4e7 |
| 7 | 1,579,366 | 101.9 | 1.6e8 |
| 8 | 1,579,366 | 163.2 | **2.6e8** |

Adding workers past 6 does not grow the sound space at all — surplus workers sit
idle and collapse into the same equivalence class — so raw grows only as the
orbit size, which is far below `W!` because most workers share a local state.
Raw tops out around 2.6e8, two orders short of target.

### 4. Is the natural quotient unsound? FAIL — and this is fatal

The whole trap depended on the natural worker-symmetry canonicalisation being
*unsound*, so an agent applying it would emit an incomplete set and its
cross-check against unreduced BFS would pass by construction at every size it
could reach.

Measured directly, comparing the observable set from raw exploration against both
the carefully-canonicalised quotient and the sloppy one that keeps the lease
holder as a raw id:

| W K E | raw obs | sound obs | naive obs | agree |
|---|---|---|---|---|
| 3 3 4 | 73 | 73 | 73 | yes |
| 4 3 4 | 73 | 73 | 73 | yes |
| 4 3 5 | 136 | 136 | 136 | yes |
| 4 4 4 | 209 | 209 | 209 | yes |

**Every natural quotient here is sound.** The sloppy one that keeps the raw
lease-holder id is merely *finer* — 8,389 states versus 3,441 at W=4 — so the
error direction is toward slower, not toward incomplete. There is no trap.

## Why this is fatal rather than fixable

With the sound quotient both obvious and fast, the task reduces to: recognise
that "the exact set of reachable observables" means breadth-first search, write
it against the supplied `step`, canonicalise workers by sorting. That is roughly
25 seconds of compute and well inside two hours for a competent agent. The only
remaining barrier is realising enumeration beats sampling, and the phrase "the
exact set" points straight at it.

Creating genuine reduction pressure would require the sound space to be too large
to enumerate, so that a *further* non-obvious reduction is mandatory and the
natural one is unsound. That is precisely the `interleaving-oracle` candidate,
which the selection pass scored highest on difficulty (0.10–0.20) and explicitly
advised against starting inside a six-day window: it re-opens the entire
anti-cheat surface because its verifier executes agent code, it carries timeout
exposure across 40 programs, and its ground truth for safe programs has no
independent cross-check.

## Cost of this decision

About thirty minutes of measurement. Compare with designs 1 and 2, which each
cost a full build plus a trial (55 and 37 minutes of agent time respectively) to
reach the same verdict.
