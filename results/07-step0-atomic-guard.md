# Step 0 for `atomic-guard-tightness`: the mechanism is real, and agents solve it anyway

Design 4. Killed in about an hour, by measurement, before any TB3 packaging.

The candidate was judged the strongest on pure difficulty of everything generated
(0.10–0.20 probability of being solved by `claude-opus-5`), and rejected only for
build cost (45–60h). It is the "XSS filter" shape the Terminal-Bench paper names
as what challenges agents: a defence graded simultaneously against a searching
adversary and against a benign corpus.

## The idea

A miniature Solana-like runtime with published semantics and a reference
single-world interpreter. The agent writes `build_guard(case) -> [Assertion]`,
producing assertions appended to a transaction and evaluated atomically after it
executes; any false assertion reverts everything.

Graded two-sided:

- revert **100%** of adversary-reachable executions that violate the stated intent
- revert **0%** of honest executions

## Part 1: the difficulty mechanism is genuinely real

Built the minimum viable runtime (System, Token, Pool, and a Router that reads its
target program id out of account data), one case shape, and both world sets
enumerated by brute force. Then tested the predicted three-way pattern:

| Guard | False reverts (honest) | Attacks missed |
|---|---|---|
| Naive: pin the simulated post-state | **35 / 36** | 0 |
| Value floors only | 0 / 36 | **9** |
| Floors + capability invariance | **0 / 36** | **0** |

The prediction held exactly. Pinning the simulated post-state catches every attack
and false-reverts on almost every honest world — in production that means
legitimate user transactions failing. Loosening to value floors eliminates false
reverts and goes blind to precisely the attacks that **move no value at all**:
`delegate`, `authority`, `close_authority`. Only the structural answer — value as
floors, capability as equality — passes both sides.

So the tension is real. It is not an artefact of the framing.

One methodology note worth recording: the first version of this harness rebuilt
the guard *per world*, which let it trivially pin each world's own outcome and
scored a perfect 0/0. The real model builds the guard **once** from the pre-state
the wallet observed at signing time, then faces whatever world materialises. That
single correction is what produced the 35/36 result.

## Part 2: the empirical difficulty probe — three independent mini-trials

The thing that has been wrong twice is not the mechanism, it is the *difficulty
estimate*. So rather than extrapolate, this was measured.

Three fresh `claude-opus-5` agents, each in an isolated workspace containing only
`SPEC.md`, the interpreter, and a stub. No scorer, no world enumerators, no attack
list. The spec states the honest perturbations and the attacker's powers in full,
so nothing is hidden; the agents had to derive the consequences. ~25 minutes each.

| Trial | Assertions | False reverts | Attacks missed | Result |
|---|---|---|---|---|
| 1 | 8 | 0 / 54 | 0 / 30 | **PASS** |
| 2 | 8 | 0 / 54 | 0 / 30 | **PASS** |
| 3 | 7 | 0 / 54 | 0 / 30 | **PASS** |

**3 of 3.** And not by luck — all three independently derived the same structural
principle the task is built around: bound value, pin capability. Trial 1 built a
420-world honest grid plus a 200,000-sample fuzz and a 12,096-world adversary
enumeration. Trial 3 wrote separate `check.py`, `proof.py` and `final.py`.

Trial 2 went further than passing. It swept 163,296 honest worlds, then
**enumerated all 61 maximally-strong assertions that hold in every honest
post-state** — the best guard achievable with an unbounded budget — and compared
its own 8-assertion guard against that upper bound. It reported 0 avoidable
misses and 171 worlds that *no legal guard can catch*, and correctly identified
that the 24 worlds the maximal set reverts and its own does not are cases where
the user receives far more than intended, which is not an intent violation.

That is an optimality proof against the assertion language, produced cold in
under half an hour.

Trial 3 swept **5,471,232 honest worlds** and 12,852 adversary worlds, ran a
leave-one-out ablation on its own assertions (dropping the lamport floor leaks
392 violations; the rest are covered by the token-amount equality in this
runtime), and then went further: it worked out **which grader predicates are even
satisfiable** in the assertion language, showing the actual-fee and actual-rent
variants are provably unsatisfiable and that exactly one predicate admits a
complete solution. It also derived that the honest `user_sys` set is two disjoint
intervals while a conjunction of assertions on one field can only express an
upward-closed set or a singleton — so the tightest legal accept-set is forced.

Trial 1 also found a genuine flaw in the case design that I had missed: with the
declared honest airdrop range overlapping the payout range, an attacker can
substitute an inbound transfer for a pool payout and produce a post-state
byte-identical to the worst honest world on every account the guard can observe.
It proved the case is undetectable under one reading of the intent and solvable
only under the other, and then implemented the solvable reading.

Trial 2 found the same flaw independently, and diagnosed the cause precisely: the
assertion language has `lamports_gte` and `lamports_eq` but no `lamports_lte`, so
the pool's payout can only be bounded from the wrong direction, and an honest
payout spanning 5,001 values makes `eq` unusable. Two of three agents identified
a limitation in my own design that I had not noticed.

## Why the small scale is not the explanation

The obvious objection is that the mini-trial runtime is far smaller than the
proposed one: four programs and one indirection, versus seven programs with
lookup-table close-and-recreate, Token2022 transfer hooks, CPI privilege
inheritance and a Loader, across ten case shapes.

That objection does not survive contact with what the agents actually did. The
task rests on **one insight** — partition post-state facts into value, which must
be bounded, and capability, which must be pinned. All three found that insight in
under 25 minutes. Scaling the runtime up multiplies the number of capability
fields to enumerate; it does not introduce a second insight. That is difficulty by
volume, which the TB3 proposal rubric rejects outright.

The candidate's own claim was "compositional depth rather than volume". The
measurement says the opposite: once the partition principle is in hand, the
remainder is mechanical closure computation.

There is also a calibration point in the estimate itself. The proposal argued a
human expert derives this in 6–9 hours *starting from* the partition principle,
which the expert already knows from production. Three agents derived the principle
itself from a cold read in 25 minutes.

## Verdict

Killed. Cost: about one hour, against a 45–60 hour build plus a trial matrix.

## Running tally

| # | Design | How it ended | Cost to find out |
|---|---|---|---|
| 1 | `reorg-safe-settlement` (planted defects) | solved by opus-5, 55m of 120 | full build + trial |
| 2 | `reorg-safe-settlement` (bounded work) | solved by opus-5, 37m of 120 | full build + trial |
| 3 | `reachable-ledger-set` | killed by sizing measurement | ~30 min |
| 4 | `atomic-guard-tightness` | killed by mini-trial, 3/3 solved | ~1 hour |

The process correction is holding: designs 3 and 4 cost hours instead of days. The
uncomfortable finding is the other one — four designs, and the models are stronger
in this domain than every estimate, mine and the judge's, predicted.

## The reusable artefact

`prototype/minitrial/` is now a general **empirical difficulty screen**: isolate a
minimal version of a candidate, give fresh agents the spec and the interpreter but
not the grader, and score what they write. Three samples in ~25 minutes, against
40–55 minutes for a single harbor trial that requires the whole task to exist
first. Any further candidate should go through this before anything is built.
