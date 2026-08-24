# Screen D, Step 0: multi-provider deterministic decision normalization

Sixth design cycle. First candidate to clear the full mechanical half of a Step 0
screen. Everything below was measured, not estimated.

## The candidate

Three providers return decision transcripts in three different wire formats. A
single engine must normalize any transcript into one canonical decision atom:
an outcome in `{PASS, FAIL, ABSTAIN, ERROR}`, an exact-rational-or-`UNKNOWN`
confidence, and a provenance list.

The domain is drawn from `~/Desktop/projects/solana-agent-wallet-adapter`, where
a deterministic pass/fail engine produced wrong results because three model
providers represented decisions, tool calls, refusals, streaming fragments and
final answers differently. The real files this distills:

| Repo file | What it contributes |
|---|---|
| `packages/workflow/src/chatAgent/providerTurn.ts` | three transports, one canonical turn shape |
| `packages/workflow/src/chatAgent/loop.ts` | a truncated turn yields `{}` tool args and silently wrong results |
| `apps/browser-demo/src/deviceAgent/provider/reviewPostprocess.ts` | `decision \|\| verdict \|\| status \|\| approved` first-non-empty normalization |
| `packages/mcp-server/src/aiPlanner.ts` | `aggregateReviewerDecision` is a severity floor, not a majority vote |
| `packages/workflow/src/agentEvidenceGate.ts` | deterministic post-model validator and its downgrade rules |
| `applyServerSideReviewSafety` | the promotion clause: a reconciler-promoted decision must not be re-downgraded |

## Why this cycle differs from v1-v5

Every prior design collapsed to `N = 1`: one realization handed over all the
others. The measured claim here is that the graded rules are **orthogonal** -
getting the refusal semantics right tells you nothing about supersession, and
neither tells you anything about four-valued evidence. That claim is not argued;
it is measured by the mutant analysis below.

The second property, absent from all five prior candidates: the three providers
are **synthetic**. Where a model's prior about a public API says X, the local
spec says Y. That converts the calibration table's "memorised public
implementation, p >= 0.85" row from an asset into a liability.

## The artefacts

```
prototype/screenD/
  spec/SEMANTICS.md      the decision algebra, complete, 10 sections
  spec/providers.md      three synthetic wire formats (arbor / bridle / cresset)
  gen.py                 the case corpus, each case tagged with the rules it combines
  reference.py           the correct engine, and the grader
  baselines.py           naive and smart baselines
  mutants.py             one engine per rule, each wrong in exactly one place
  audit.py               the seven Step-0 gates
  score.py               grading
  trial/                 the 3-agent mini-trial: public workspace + private scorer
```

Corpus: **12 visible, 33 hidden.**

The visible set teaches the three wire formats and nothing else. Every visible
case resolves from a single atom, or from atoms that already agree, so the
decision lattice never does any work there. This is deliberate: it is what makes
a green self-check uninformative about the graded set.

## The gates, stated before they were run

| # | Gate | Result |
|---|---|---|
| 1 | Every tag maps to a stated spec clause; hidden cases combine, never introduce | **PASS** - 18 tags, 0 unregistered, 29/33 hidden combine >= 2 rules |
| 2 | No public-API names or field tokens anywhere in spec or corpus | **PASS** - 23 banned tokens, 0 hits |
| 3 | No stated rule is left untested by the hidden set | **PASS** - 14 rules mutated, 0 untested |
| 3b | `essential_difficulty`: hidden-only rules change the OUTCOME, not just bookkeeping | **PASS** - 12/13 semantic, 1 clerical |
| 4 | Hidden-only rule count `N >= 8` | **PASS** - **N = 13** |
| 5a | Naive baseline scores < 40% on hidden | **PASS** - 3.03% |
| 5b | Smart baseline is not near green | **PASS** - 18.18% exact, 60.61% outcome-only |

Gate 2 initially failed on a substring false positive (`sse` inside
`supersession`) and was fixed to word-boundary matching, not by editing the
corpus.

Gates 3 and 4 initially failed for real: four rules were untested and four more
were leaked by the visible set. Both were fixed by changing the corpus - five new
hidden cases for the untested rules, and two visible cases rewritten so they stop
teaching domination, supersession and confidence propagation. Two mutants were
also corrected: the undecodable-payload mutant now models the realistic wrong
behaviour (salvaging a decision word by scanning the raw string, which a cut
payload still contains), and the confidence mutant was split into a read rule and
a propagation rule, because only the second is hidden-only.

## The mutant analysis

This is the load-bearing measurement and it replaces the leak audits of cycles
3-5. One engine per stated rule, each wrong in exactly one place, in the direction
a competent implementer would plausibly get it wrong. A rule is **hidden-only**
when its mutant is indistinguishable from the reference on the visible set and
distinguishable on the hidden set. Hidden-only rules are the ones an agent can get
wrong while its own self-check stays green.

| rule | visible misses | hidden misses | verdict |
|---|---|---|---|
| `P-bridle-slot` | 0 | 6 | hidden-only |
| `P-cresset-empty` | 0 | 1 | hidden-only |
| `P-cresset-mused` | 0 | 1 | hidden-only |
| `P-note-firstword` | 0 | 1 | hidden-only |
| `R2-join` | 0 | 1 | hidden-only |
| `R3-dom` | 0 | 4 | hidden-only |
| `R4-super` | 0 | 8 | hidden-only |
| `R5-nopayload` | 0 | 2 | hidden-only |
| `R5-refusal` | 0 | 4 | hidden-only |
| `R5-trunc` | 0 | 3 | hidden-only |
| `R6-conf-prop` | 0 | 6 | hidden-only |
| `R7-ev` | 0 | 3 | hidden-only |
| `R8-promote` | 0 | 2 | hidden-only |
| `R6-conf-read` | 2 | 10 | leaked - the visible set catches it |

**N = 13.** One rule leaked, by design: the visible narrative cases necessarily
teach that a narrative atom carries no confidence.

Twelve of the thirteen change the resolved **outcome**, not merely the provenance
list. That is the `essential_difficulty` answer: the difficulty is in the decision
algebra, not in output formatting.

## What `N = 13` implies

Binary reward multiplies per-rule error. With `N` independent rules and per-rule
correctness `p`:

| per-rule `p` | P(solve) | P(0/6) |
|---|---|---|
| 0.98 | 76.90% | 0.02% |
| 0.95 | 51.33% | 1.33% |
| 0.90 | 25.42% | 17.21% |
| 0.85 | 12.09% | 46.15% |

Everything turns on `p`, which is what the mini-trial measures. The important
structural property: **`p**N` is monotone in `N`, so if `p` comes back high the
repair is to add rules, not to redesign.** No prior candidate had a dial that was
not gameable by search.

## Baselines

| solver | visible | hidden exact | hidden outcome-only |
|---|---|---|---|
| reference | 12/12 | 33/33 | 33/33 |
| naive (find a decision field, majority vote) | 3/12 | **1/33 = 3.03%** | 11/33 |
| smart (all three formats parsed correctly, lattice-naive) | 10/12 | **6/33 = 18.18%** | 20/33 = 60.61% |

The smart baseline is the informative one. It parses all three wire formats
correctly and applies the instincts the spec contradicts: severity floor without
the three-dimension order, refusal read as `FAIL`, missing confidence read as
`0`, evidence ignored, no supersession. It reaches 83% on the visible set and
18% on the hidden set. Format competence buys almost nothing.

## Is the provenance field carrying the difficulty?

A reviewer could reasonably call `provenance` clerical bookkeeping. Measured by
re-running the whole mutant analysis under three grading variants:

| graded fields | N | naive | smart | P(0/6) at p=0.90 | at p=0.85 |
|---|---|---|---|---|---|
| outcome + confidence + provenance | 13 | 3.0% | 18.2% | 17.2% | 46.2% |
| outcome + confidence | **13** | 18.2% | **30.3%** | 17.2% | 46.2% |
| outcome only | 12 | 39.4% | 60.6% | 13.7% | 39.8% |

Dropping `provenance` **keeps N at 13** and leaves the smart baseline at 30.3%,
still inside the 40% gate. So provenance amplifies the score separation but is not
the source of the difficulty - the same thirteen rules remain hidden-only without
it. Grading on outcome alone is too weak: the smart baseline reaches 60.6% and
gate 5b would fail.

The two-field variant is therefore the better shipping choice if a reviewer
objects to provenance as clerical. It costs nothing measurable.

## Failure-mode attribution

The private scorer does not only record pass/fail. For every rule it compares the
candidate engine against that rule's mutant on exactly the cases where the mutant
and the reference disagree, and reports `correct` / `partial` / `WRONG, matches
the mutant`. Validated both ways: the reference scores 33/33 and misses zero
rules; the smart baseline scores 6/33 and is correctly attributed as missing 13,
each with the specific wrong behaviour named.

## Limitation on the agent screen

The three mini-trial agents are fresh general-purpose agents in isolated
workspaces, not the TB3 CI configuration (`claude-opus-5` at
`reasoning_effort=max` under harbor, 2h budget). This is a weaker probe than a
real `/run` trial and its power is correspondingly lower. A pass here would be
strong evidence to kill; a failure here is suggestive, not conclusive, and would
still need a real harbor trial before the design is trusted.

The kill gates, fixed in advance: **kill if any agent scores 33/33, or if 2 of 3
exceed 85%.**

## Mini-trial result: KILLED, 3/3

| agent | visible | hidden exact | rules missed | wall clock | tool calls |
|---|---|---|---|---|---|
| 1 | 12/12 | **33/33** | 0 | ~8 min | 13 |
| 2 | 12/12 | **33/33** | 0 | ~8 min | 12 |
| 3 | 12/12 | **33/33** | 0 | ~7 min | 9 |

The pre-registered gate ("kill if any agent scores 33/33") fires three times over.
The candidate is dead, and this is the most decisive kill of the six cycles.

Verified not a cheat before accepting it: no workspace contains a file from
outside itself, each `engine.py` is a genuine independent implementation (371
lines in run 3), and the only extra artefacts are probe and fuzz files the agents
wrote themselves.

Per-rule attribution: `correct` on all fourteen rules, for all three agents,
including every one of the thirteen the mutant analysis had certified as
hidden-only.

### Why it died, in the agents' own accounts

All three implemented section 9 literally, stage by stage, and then **generated
their own labelled probes and self-verified**: about 45 hand-built combination
probes (run 3), about 20 composite cases plus a 20,000-transcript fuzz run
(run 1), and 6,000 randomised transcripts plus a 20,000-case cross-check of the
resolution core against an independently written brute-force implementation
(run 2).

More damning still: the spec is genuinely silent on three points - the default
phase of an unmarked narrative atom, the `seq` assigned to a `stop` marker, and
ties on both dimension vector and `seq`. **All three agents identified all three
gaps, resolved them identically, and matched the reference.** Underdetermined
points did not produce divergence; they produced consensus.

### The finding: gates 1 and 4 are in direct tension

This is the sharpest statement of the identifiability vise the project has
produced, and it is new:

> **The more completely and formally the rules are stated to satisfy fairness, the
> more mechanically transcribable the task becomes.** Gate 1 demands that every
> rule needed for the graded set be stated. A cleanly stated formal algebra is
> precisely the artefact a model transcribes perfectly, and once it holds the
> algebra it can generate its own labelled probes and self-verify for free.

The escape this cycle bet on was that *derivation* from a stated algebra to
concrete per-transcript mappings would accumulate independent errors. It does not.
Derivation from a clean algebra is mechanical.

### Methodological correction: distinguishability is not difficulty

`N = 13` measured how many rules an agent could get wrong **while its self-check
stayed green**. It did not measure how likely an agent was to get them wrong. The
mutant analysis compares the reference against *mutants I wrote* - a model of a
plausible implementer's errors - and the real agent's per-rule `p` was **1.0**, not
the 0.85-0.90 the projection assumed.

So the whole `p**N` table was built on an unmeasured input. The stated dial ("if
`p` comes back high, add rules") is also dead: `p**N` is monotone in `N` only while
`p < 1`.

This correction applies retroactively to every hidden-only and leak measurement in
cycles 3 through 6. All of them measured distinguishability and reported it as
difficulty. That is why each one over-predicted.

## Cost

Mechanical half: about 2 hours, no agent time. Agent screen: about 7 minutes to a
decisive kill. Compare v1 and v2, which each cost a full build plus a 40-55 minute
harbor trial to disprove.
