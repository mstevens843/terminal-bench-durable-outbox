# F2 gate: machine-checkable authorization justification

**Status: DIES. The mutants split correctly, and it dies anyway — because the
agent can verify its own answer perfectly, cheaply.**

## The candidate

An agent action is permitted when some policy clause is satisfied by available
evidence. The engine must emit a proof — which clause, which facts — and the
verifier checks both directions:

- **sufficiency**: the cited facts satisfy the cited clause
- **necessity**: removing any cited fact breaks it, so nothing is over-cited

Production story is real and Klavis-adjacent: an auditable approval must say
*why* an action was permitted, in a form a third party can machine-check.

## The gate

200 generated instances (12 facts, 8 clauses, bodies of 2–4), 149 satisfiable.
Four provers, one correct and three mutants.

```
  correct      PASS
  M-overcite   {'necessity': 149}
  M-undercite  {'sufficiency': 149}
  M-generic    {'sufficiency': 149}

  opposite failure modes: {'necessity'} vs {'sufficiency'} -> True
```

The required pair splits cleanly: over-citing fails necessity, under-citing fails
sufficiency, on every instance. By the structural criteria used for every earlier
gate, this looked alive.

## Why it dies anyway

The decisive measurement was never the mutant split. It was the cost to the
*agent* of checking its own work:

```
subset tests to prove your own proof minimal : min=3   median=7    max=32
ops to BRUTE FORCE a guaranteed-minimal proof: min=12  median=179  max=1068
brute-force proofs that verify clean         : 50/50
```

Necessity is decided by removing each cited fact and re-testing — a handful of
subset tests. Exhaustive minimisation over every clause is a few hundred
operations. **A ten-line brute-forcer produces a guaranteed-correct proof on
every instance**, verified: 50 of 50 clean.

So the agent's local self-check is **complete**, not misleading. `FINDINGS.md` is
explicit that the target is an agent whose own verification is incomplete or
wrong; here it is neither. This is route symmetry, measured: the agent's route
(enumerate and check) strictly dominates the human's, and it terminates in
microseconds.

Making it expensive would require scaling the clause set until minimisation is
costly — which converts the task into compute-bound busywork, i.e. difficulty by
timeout, which the assignment excludes and the rubric rejects.

Kill criteria hit:
- *"minimality is trivial to brute force for all instances"* — median 179 ops.
- *"a simple exhaustive local checker gives the agent the full answer cheaply"* —
  50/50.

## F3, killed on paper

Capability revocation closure was to be paper-tested only, and only if F1 and F2
died quickly. Both did, and F3 dies for the same reason F2 just did — with the
prior evidence pointing the same way.

The task is a transitive closure over a delegation graph with exact set
equality. That is enumerable, locally decidable, and cheaply self-verifiable: the
agent computes the closure, computes it a second way, and compares. Design 4
already measured agents doing exactly this kind of work extremely well — one
enumerated 5.4 million worlds and *proved its own answer optimal*.

No reason was found to think it is anything other than lattice/set closure, so
per instruction it was not built.

## What this adds to the boundary

A third constraint, and this one has a number attached:

> **Not cheaply self-verifiable.** If the answer is determined by public
> artifacts and the check is a short local procedure, the agent enumerates,
> verifies, and is done. Difficulty cannot come from a property the agent can
> confirm about its own output in a few hundred operations.

Combined with the earlier two (`results/23`–`26`):

| # | constraint | source |
|---|---|---|
| 1 | not epistemic — a hatch is required for fairness, and the hatch defuses or is blocked | bounded window, budget |
| 2 | not timing — this driver leaves no window between check and use | budget `M-race`, policy `M-snapshot` |
| 3 | not cheaply self-verifiable — enumerate-and-check dominates | **this gate, measured** |
