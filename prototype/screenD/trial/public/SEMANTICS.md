# Decision normalization semantics

This document states every rule. Nothing needed to grade a transcript is withheld.
Hidden transcripts **combine** these rules; they never introduce a new one.

## 1. The canonical decision atom

Every provider event that carries decision-relevant information normalizes to one atom:

```
Atom = {
  outcome:    PASS | FAIL | ABSTAIN | ERROR
  confidence: a rational in [0,1]  OR  UNKNOWN
  channel:    STRUCTURED | NARRATIVE
  phase:      TERMINAL | PROVISIONAL
  authority:  GATE | MODEL
  seq:        the 0-based index of the event within its transcript
  evidence:   CHECKED_PRESENT(ids) | CHECKED_EMPTY | CHECKED_UNAVAILABLE | NOT_CHECKED
}
```

The engine emits exactly one **resolved atom** per transcript.

## 2. The outcome lattice

Outcomes form a total order under absorption. Joining two outcomes yields the greater:

```
PASS  <  FAIL  <  ABSTAIN  <  ERROR
```

Read it as fail-closed severity:

- `PASS` is the identity. It survives a join only against other `PASS`.
- `FAIL` absorbs `PASS`. A reached negative decision beats a reached positive one.
- `ABSTAIN` absorbs `FAIL` and `PASS`. No decision was reached, so no decision may be reported.
- `ERROR` absorbs everything. The pipeline faulted; whatever was produced is not trustworthy.

**This is a join, not a vote.** The count of atoms on each outcome is never consulted.

## 3. The three precedence dimensions

Atoms carry three independent dimensions. Each is a two-element order:

```
STRUCTURED  >  NARRATIVE     (channel)
TERMINAL    >  PROVISIONAL   (phase)
GATE        >  MODEL         (authority)
```

**Domination.** Atom `x` dominates atom `y` when `x` is strictly greater on at
least one dimension and not less on any other. A dominated atom is **discarded
before the join of section 2**.

Because the three dimensions form a partial order, two atoms can be incomparable
(for example STRUCTURED+PROVISIONAL against NARRATIVE+TERMINAL). Incomparable
atoms are both retained and both enter the join.

## 4. Supersession

Two **retained** atoms that agree on all three dimensions are duplicates of one
position. The one with the **higher `seq`** supersedes the other, which is discarded.

Supersession applies only between atoms identical on all three dimensions. A later
`PROVISIONAL` never supersedes an earlier `TERMINAL`, because they differ on phase
and the earlier one already dominates.

## 5. Refusal, blocking and faults

A provider may end a transcript without a decision. Three distinct cases:

| Situation | Outcome | Reason |
|---|---|---|
| The model declined to decide | `ABSTAIN` | a decision was possible and was withheld |
| The provider prevented the decision (content block) | `ABSTAIN` | no decision was reached; the request itself is not at fault |
| The transport faulted (truncation, mid-stream error, empty terminal) | `ERROR` | the output is incomplete, so nothing in it is trustworthy |

A refusal or block is **never** `FAIL`. `FAIL` means a negative decision was reached.

**Truncation is a fault.** Any transcript whose finalization marker reports a
length cutoff yields an `ERROR` atom at `TERMINAL/STRUCTURED/MODEL`, in addition
to whatever atoms were parsed before the cutoff.

**A structured payload that does not decode to a JSON object yields no atom at
all.** It is never treated as an empty object, and never contributes a default
outcome. This is the ordinary consequence of a cutoff landing mid-payload.

## 6. Confidence

`UNKNOWN` is not `0`. It is a bottom that propagates:

- `join(UNKNOWN, anything) = UNKNOWN`
- `join(a, b) = min(a, b)` for two rationals

A field that is absent, or present as JSON `null`, is `UNKNOWN`. Only an explicit
rational in `[0,1]` is a value. Confidence is joined across the **retained** atoms
only, using the same retention rules as section 3 and 4.

## 7. Evidence three-valued semantics

An evidence field distinguishes four states, which are **not** interchangeable:

| Shipped form | Meaning | Effect on **that atom's own outcome** |
|---|---|---|
| a non-empty list | `CHECKED_PRESENT` | none |
| `[]` (empty list) | `CHECKED_EMPTY` - checked, nothing found | none |
| `null` | `CHECKED_UNAVAILABLE` - lookup failed | the atom's outcome is joined with `ABSTAIN` |
| field absent | `NOT_CHECKED` | the atom's outcome is joined with `ERROR` |

The raise happens **when the atom is built**, before domination and supersession.
An atom raised this way keeps its own channel, phase, authority and `seq`.

`CHECKED_EMPTY` is a positive finding. It never degrades an outcome.

## 8. Gate authority and the promotion clause

A `GATE` atom is deterministic and dominates any `MODEL` atom sharing its channel
and phase, by section 3.

**The promotion clause.** When a transcript carries an explicit
`promoted: true` marker on a `TERMINAL/STRUCTURED/MODEL` atom, that atom is
re-tagged `authority = GATE` before domination is computed. This models a
deterministic reconciler that has already verified the model's decision against a
stated user rule, and it must not be re-dominated by a gate signal computed
earlier in the pipeline.

Promotion re-tags authority only. It changes neither the outcome nor the phase nor
the channel, and it does not exempt the atom from sections 2, 4, 5, 6 or 7.

## 9. Resolution procedure

1. Parse the transcript into atoms per `providers.md`.
2. Apply section 8 re-tagging.
3. Discard dominated atoms (section 3).
4. Discard superseded atoms (section 4).
5. Join the outcomes of what remains (section 2). That is the resolved outcome.
6. Join the confidences of what remains (section 6).
7. Emit `provenance` as the ascending-`seq` list of the retained atoms' `seq` values.

An empty retained set is itself a fault: resolve to `ERROR` with `UNKNOWN`
confidence and empty provenance.

## 10. Output contract

```json
{"outcome": "PASS|FAIL|ABSTAIN|ERROR",
 "confidence": <rational as a decimal string> | "UNKNOWN",
 "provenance": [<seq>, ...]}
```
