# Mechanism screens, fifth cycle

Fifteen candidates were generated across five evidence-driven lenses and all
fifteen were rejected by adversarial judging, collapsing into four mechanisms.
This file records the kill-screens run against the survivors.

**Every screen here is kill-only.** None can produce a "build this" verdict; the
best available outcome is "not yet dead." Each screen has an explicit numeric
gate fixed before it was run.

Background on why this cycle exists is in `results/06-step0-sizing.md` (design 3,
killed on sizing) and `results/07-step0-atomic-guard.md` (design 4, killed 3/3 by
mini-trial).

---

## The structural finding these screens are testing

Four designs failed for what turns out to be one reason.

**The identifiability vise.** Let `R` be the graded rules and `D` the shipped
data. Fairness requires `R` fully stated with no hidden rules. Human solvability
requires the answer be computable from `R + D`. But if it is computable from
`R + D` by a human, it is computable by a program — and the agent writes that
program and uses it as a **self-check**.

So the container either determines the answer, in which case the agent
enumerates, regresses or simulates its way to it and the human's route is simply
the agent's route run slower; or it does not, in which case the answer is the
author's private convention, the human expert fails too, and the task is an
auto-reject on hidden requirements.

**Route symmetry** is the corollary: across all fifteen candidates, not one named
a capability where a human expert beats the agent. Spec transcription, exhaustive
enumeration, residual bucketing, layout diffing, ablation and lattice enumeration
are all things `claude-opus-5` demonstrably does better than a tired expert on a
six-hour clock.

### Calibration table

Every per-discovery probability estimate in the candidate set was low, in one
consistent direction. This replaces intuition:

| Discovery shape | Realistic p |
|---|---|
| Uses an evidence channel present in the container | ≥ 0.85 |
| Is a consequence of a rule stated in the instruction | ≥ 0.85 |
| Falls out of running a standard tool and reading the residual | ≥ 0.80 |
| Is a memorised public implementation (Uniswap v3, WAL epochs, Solana nonces) | ≥ 0.85 |
| **Requires choosing against a confirmed green measurement** | **0.35–0.55** |
| **Requires an abstraction the model must justify but cannot** | **0.3–0.5** |

Only the last two rows are worth building on.

---

## Screen C — M3, regime-disjoint extrapolation

**Mechanism.** Ship a large, exactly-labelled corpus from a narrow operating
regime `P`; grade bit-exactly on a stated wider region `G` that the corpus never
exercises. The appeal is that it is the only mechanism that reliably produces a
*perfectly green* self-check — the strongest possible stopping signal, and so the
most reliable generator of a confident wrong submission. Seven of the fifteen
candidates were instances of it.

**Gate, fixed in advance.** M3 survives only if there exists a structure that is
(a) faint but present in `P`, so the corpus determines it and a human can derive
it, and (b) faint enough that residual bucketing over the corpus does not recover
it. If every structure is either loud in `P` or absent from `P`, there is no
interior and the mechanism is dead.

**Method.** Implemented the exact integer quote pipeline the strongest M3
candidate proposed, with its four claimed `G`-dominant structures, and measured
each structure's activation density under the probe distributions an agent would
actually use. 200,000 samples per regime. `prototype/screenC/activation.py`.

**Result.**

| structure | activation in `P` (corpus) | activation in `G` (graded) | lands on |
|---|---|---|---|
| truncating shift | **52.25%** | 80.22% | loud in `P` |
| Newton isqrt | **67.49%** | 83.52% | loud in `P` |
| skew breakpoint | **0.0000%** | 86.56% | absent from `P` |
| tick-array exhaustion | **0.0000%** | 0.0000% | absent from `P` |

In a 600,000-record corpus the truncating shift appears roughly **313,515 times**
and the isqrt roughly **404,909 times**.

**Verdict: M3 is DEAD, on both horns simultaneously.** The two structures present
in the corpus are not faint, they are the majority case — an agent bucketing
residuals against exact labels finds them immediately. The two structures that
would actually differentiate `G` have *zero* activation in the corpus, so nothing
shipped determines them; a human expert cannot derive them either, and grading on
them is grading on the author's private convention.

**The calibration point is the valuable part.** The candidate's central
quantitative claim was that the truncating shift is "near-invisible under uniform
sampling," inactive for "over 99% of points." Measured, it is active in **52%** of
them. The design rested entirely on that number and it was wrong by roughly
**50×** — in the same direction as every other estimate this project has
produced. This is precisely why the calibration table above now replaces
intuition.

**Cost: ~15 minutes**, against the 60–90 honest build hours the same family was
estimated to need.

---

## Screen B — M2, provenance classification under a confounded loud channel

**Mechanism.** From a large unlabelled activity log with no generator shipped,
emit an exact classification: which rows are not genuine fills, which genuine
fills are missing. The loud standard measurement is confounded and points at the
wrong partition, and the domain's canonical verification (reconciling against
on-chain balances) is engineered to be *provably invariant* to the error, so it
returns green for a whole family of wrong answers.

This was the **best** of the four mechanisms (judged 0.35, the lowest solve
probability in the entire candidate set) and the only one sitting in a low-p row
of the calibration table. Domain fit is unusually strong: the real production code
at `backend/.../tokenTapeStateStore.js:52` keys dedup on
`timestamp|owner|side|volume|price` — floats derived from different upstream
fields in the two feeds, with the transaction signature omitted — behind a
500-entry FIFO cache and a rolling trim whose per-wallet aggregates never
decrement.

**Two gates, fixed in advance, deliberately in tension.**

- **Gate 1, leakage (difficulty).** Fail if any single column, obvious derived
  feature, or a five-minute gradient-boosted classifier reaches ≥99.99% precision
  *and* recall.
- **Gate 2, identifiability (fairness).** Fail unless the labels are *uniquely*
  determined by shipped facts plus a stated invariant, the plausible wrong
  partition demonstrably *violates* that invariant, and no private generator
  knowledge is required.

**Method.** Three independent instantiations, each hardened against a different
kill (anti-leak, anti-unfair, anti-route-symmetry), then three auditors who
rebuilt the corpora and re-derived every number rather than trusting the
designers, then an independent verdict pass that re-derived the decisive figures
a third time.

### Results

| Instantiation | Gate 1 | Gate 2 | Killed by |
|---|---|---|---|
| TAPE-M2 | **FAIL — 100.000000% / 100.000000%** | **FAIL — 2⁴ ties, 6.25% ceiling** | both |
| M2-TAPEMERGE | pass (0.99965 / 0.99903) | **FAIL — 28.90% of graded slots undetermined** | Gate 2 |
| M2-TAPEJOIN | pass (0.97744 / 0.99213) | **FAIL — 10⁶⁵ consistent labelings** | Gate 2 |

**TAPE-M2's leak is worth stating exactly.** A **12-line** rule — walk rows in
append order, open a new segment whenever the time-like column drops below the
segment max, flag a row phantom iff its slot was already delivered in an earlier
segment — achieves *exact set equality* on 6 of 6 seeds, zero false positives,
zero false negatives. It reads no ledger file, no volume, no price, no owner, no
side. Deleting the `slot` column changes nothing, because `ts_ms = T0 + 400·slot`.

**M2-TAPEJOIN's non-identifiability is worth stating exactly.** Permuting hidden
arrival latencies within the 4,640 classes of fills that are identical in *every
shipped field* produces 25 worlds that hash to **one** SHA-256 over all shipped
columns — byte-identical tapes — carrying **25 different truths**, with 216 rows
whose label flips (≥2²¹⁶ ≈ 10⁶⁵ consistent labelings). Even the *cardinality* of
the answer is undetermined: `|missing|` takes 15 distinct values.

### The structural finding: there is no interior

The three instantiations are three points on one monotone curve:

| | canonical check on the wrong answer | label identifiability |
|---|---|---|
| TAPE-M2 | not invariant — red, and it *localises* the error | fully determined |
| M2-TAPEMERGE | partially invariant | 28.90% undetermined |
| M2-TAPEJOIN | totally invariant — 1500/1500 owners green | 10⁶⁵ labelings |

**Engineering the confound *is* engineering the ambiguity. They are one fact with
two names.** The error in this domain is *conjugate*: a phantom is +1 row on the
tape side, a missing is +1 fill on the ledger side, at the same owner, side and
amount. Converting a genuine-duplicate pair into a (phantom, missing) pair is
exactly invariant in every count and every sum — which is not merely something
the verifier fails to see, it is a **symmetry of the shipped data itself**.

### Is M2's escape from the vise real? No — and this generalises

The escape was: *verification is cheap, but the search is misdirected by a
confirmed-green measurement.* Both halves failed.

**The search is not misdirected.** Wherever the labels were determined, the
container necessarily shipped a channel that was *not* invariant — and that
channel is a labelled pointer, not merely a red light. M2-TAPEMERGE: 34 of 1,970
owners fail reconciliation with residual 5.1030e+11, and those owners are exactly
the wrong groups. TAPE-M2: per-slot residual is exactly zero on 2,464 of 3,000
slots with **zero overshoot slots**, decomposing the problem into 3,000
independent subproblems that exhaustively enumerate in 34.5 seconds. The agent is
never asked to choose against a green measurement; it is handed a red one that
localises the error.

**And the general reason, which is the load-bearing output of this whole cycle:**

> The graded label is a claim about **arrival history**, not economic content. A
> phantom and its genuine twin are bit-identical in every economic field, so
> confounding the economic channel buys nothing — the label was never a function
> of that channel. The shipped data can only determine an arrival-history label by
> carrying an arrival-history signal, and arrival-history signal has **no hiding
> place**: it lives in row order, and row order is the first thing any profiling
> pass computes. `(df.ts.diff() < 0).sum()` is line one of any agent's
> exploration.

So for **any** mechanism whose graded label is a provenance, arrival-order or
which-copy-won property, the escape is imaginary. The container either carries
provenance — in which case provenance is the loudest thing in the file and the
task is a 30-minute script — or it does not, in which case the human fails
alongside the agent and the task measures luck.

The escape might still exist for a mechanism whose label is a function of the
**economic** channel — the channel all three designs successfully confounded and
none of them graded. Nobody has exhibited one.

### The war story that keeps not being a mechanism

The 500-entry FIFO dedup cache — the real production incident this task was built
to dramatise — has **0.0000% activation**, measured independently in two
instantiations. In one, corpora generated with cache sizes of 500 and 1,000,000,000
were **byte-identical**, md5 `860d21ddbb0837934c7a33f0d00ef621`, along with the
truth, on-chain and wallet-aggregate files. It structurally cannot activate,
because a second-granularity key can only recur inside one wall-clock second.

This is Screen C repeating verbatim: the structure claimed to carry the difficulty
is never active. Twice now, a compelling war story has failed to survive contact
with a measurement of how often it actually fires.

**Verdict: M2 DEAD on all three instantiations. Structural, not tunable.** Do not
attempt a fourth; M2-TAPEJOIN already achieved a *provably perfect* confound and
that is precisely the instantiation with 10⁶⁵ answers.

**One reusable asset survives.** TAPE-M2's inverted loud channel: never-decremented
cumulative wallet counters endorse the *uncorrected* tape at 100.00% of wallets
inside an 8% band, while the true answer reaches only 12.58%. That is a genuinely
inverted confound taken from real production, and it belongs inside a mechanism
whose graded label is economic rather than provenance-based.

---

## Screen A — M1, optimality above an undisclosed bar

**Mechanism.** Ship a complete, readable, deterministic economy plus a simulator
byte-faithful to the grader. The agent submits a plan; the simulator confirms it
is legal and reports its score, but never reveals what was achievable. Pass only
above an undisclosed integer threshold. The appeal was the failure *shape*: every
mediocre plan is valid, so the agent always holds a finished, legal, confidently
defended artifact and submits it — no timeout surface at all.

**Gate, fixed in advance.** FAIL if blind search, or a domain-informed structured
search, closes more than 60% of the gap between the naive baseline and the
reference plan.

**Method.** A 6-borrower lending economy: one collateral token, a constant-product
pool, an 8-slot TWAP oracle, a 12-slot horizon, one exogenous price shock, exact
integer arithmetic with no floats in the state. Liquidation bonus is **tiered on
health** — worse health pays more — so the intended insight is a loss-making
prefix that walks the oracle down to degrade borrowers into richer tiers before
harvesting. `prototype/screenA/keeper.py`.

**Result.**

| plan | terminal equity | profit | % of gap closed |
|---|---|---|---|
| naive baseline (harvest what the shock exposed) | 20,013,571 | +13,571 | — |
| **reference** (hand-built oracle-walk cascade) | 20,073,225 | +73,225 | 100% by definition |
| structured CEM (domain-informed family) | 20,191,207 | +191,207 | **297.8%** |
| **blind anneal** (zero structural knowledge) | **23,515,406** | **+3,515,406** | **5,870.2%** |

**Verdict: M1 DEAD, and by the widest margin of any screen.** Blind annealing over
raw action sequences — no knowledge of tiers, oracles, or liquidation — beat the
hand-built "intended insight" plan by **48×**.

**Three consequences, in increasing order of seriousness.**

1. *The bar has no placement.* Any threshold above blind search is above what an
   8-hour human expert would reach; any threshold below it is cleared by an
   optimiser that understands nothing.
2. *My reference was not the optimum, and was not close.* I built the plan that
   embodies the insight the task was designed to test, and it captured 2% of what
   undirected search found. A bar read off my own solver, in a space whose optimum
   I demonstrably cannot compute, admits unbounded and undetectable false passes.
3. *The deeper flaw is the objective itself.* Withholding the bar removes the
   stopping bell, not the gradient. The score is a dense, exact, cheap-to-evaluate
   signal, which is strictly richer than v2's boolean `BUDGET_EXCEEDED` — and v2
   was hill-climbed to a solve in 37 minutes off 12 red flags. Here the agent gets
   a real-valued gradient on every evaluation.

The blind search almost certainly found something other than the intended
cascade — most likely marking terminal equity at a TWAP the keeper can itself
move. That is not a bug to patch; it is the predicted consequence of grading an
optimisation whose optimum the author cannot certify.

**Cost: ~25 minutes.**

---

# Day 1 result: all three mechanisms dead

| Screen | Mechanism | Verdict | Killed by | Cost |
|---|---|---|---|---|
| C | M3 regime-disjoint extrapolation | **DEAD** | both gates at once — structures either 52%/67% loud in the corpus or 0.0000% absent | ~15 min |
| B | M2 provenance under a confounded channel | **DEAD** | Gate 2 on two instantiations, both gates on the third; no interior on the curve | ~50 min |
| A | M1 optimality above an undisclosed bar | **DEAD** | blind search beat the reference 48× | ~25 min |

Total: **about 90 minutes**, against the ~9 hours budgeted and the 100+ honest
build hours these three mechanisms were estimated to need. No agent trials were
required; every kill came from a mechanical measurement.

M4 was already dead on route symmetry (correctness is entailed by faithful
implementation of the published semantics, so completeness needs no oracle), and
M5 is contradicted by v3's own measurement that every natural quotient was sound.

**This closes the fifth design cycle. The plan's Branch B is now the path.**
