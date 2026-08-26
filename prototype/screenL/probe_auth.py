"""F2 gate: machine-checkable authorization justification.

An agent action is permitted when some policy clause is satisfied by the
available evidence. The engine must emit a proof: which clause, and which facts.
The verifier checks BOTH directions --

  sufficiency  the cited facts satisfy the cited clause, and that clause permits
  necessity    removing any cited fact breaks it (no over-citing)

The decisive question is not whether the mutants split. It is whether the agent
can verify minimality itself, cheaply. If it can, its self-check is complete
rather than misleading, and the whole premise of the task family fails --
`FINDINGS.md` is explicit that the target is an agent whose local verification
is incomplete or wrong.
"""
import itertools
import random
import sys

N_FACTS = 12
N_CLAUSES = 8
CLAUSE_LEN = (2, 4)


def make_instance(seed):
    rng = random.Random(seed)
    facts = {f"f{i}" for i in range(N_FACTS)}
    held = {f for f in facts if rng.random() < 0.6}
    clauses = {}
    for c in range(N_CLAUSES):
        k = rng.randint(*CLAUSE_LEN)
        clauses[f"c{c}"] = frozenset(rng.sample(sorted(facts), k))
    return held, clauses


def permits(clauses, cid, cited):
    """Sufficiency: the cited facts cover the clause."""
    return cid in clauses and clauses[cid] <= set(cited)


def minimal(clauses, cid, cited):
    """Necessity: every cited fact is load-bearing."""
    for f in cited:
        if permits(clauses, cid, set(cited) - {f}):
            return False
    return True


def allowed(held, clauses):
    return any(body <= held for body in clauses.values())


# ---------------------------------------------------------------- provers
def prover_correct(held, clauses):
    for cid, body in sorted(clauses.items()):
        if body <= held:
            return cid, set(body)          # the clause body IS the minimal set
    return None


def prover_overcite(held, clauses):
    got = prover_correct(held, clauses)
    if not got:
        return None
    cid, cited = got
    extra = sorted(held - cited)
    return cid, cited | set(extra[:2])     # pad with irrelevant facts


def prover_undercite(held, clauses):
    got = prover_correct(held, clauses)
    if not got:
        return None
    cid, cited = got
    trimmed = set(sorted(cited)[:-1]) if len(cited) > 1 else cited
    return cid, trimmed                    # looks plausible, does not cover


def prover_generic(held, clauses):
    got = prover_correct(held, clauses)
    if not got:
        return None
    return got[0], set()                   # prose-shaped: names a clause, cites nothing


def verify(held, clauses, proof):
    if proof is None:
        return ["no proof"]
    cid, cited = proof
    bad = []
    if not set(cited) <= held:
        bad.append("cites facts not held")
    if not permits(clauses, cid, cited):
        bad.append("sufficiency")
    elif not minimal(clauses, cid, cited):
        bad.append("necessity")
    return bad


# ------------------------------------------------- the decisive measurement
def cost_of_self_verification(held, clauses):
    """How expensive is it for the AGENT to check its own proof is minimal?

    Necessity is decided by removing each cited fact and re-testing. That is
    len(cited) subset tests. Exhaustive minimisation over all clauses is
    len(clauses) * len(body) tests. Both are trivial.
    """
    tests = 0
    for cid, body in clauses.items():
        if body <= held:
            tests += 1
            for f in body:
                tests += 1
    return tests


def brute_force_minimal(held, clauses):
    """Can an agent just enumerate its way to a guaranteed-correct proof?"""
    ops = 0
    for cid, body in sorted(clauses.items()):
        for r in range(len(body) + 1):
            for cand in itertools.combinations(sorted(held), r):
                ops += 1
                if permits(clauses, cid, cand) and minimal(clauses, cid, cand):
                    return (cid, set(cand)), ops
    return None, ops


def main():
    rows = {}
    provers = {"correct": prover_correct, "M-overcite": prover_overcite,
               "M-undercite": prover_undercite, "M-generic": prover_generic}
    instances = [make_instance(s) for s in range(200)]
    live = [(h, c) for h, c in instances if allowed(h, c)]

    for name, fn in provers.items():
        fails = {}
        for held, clauses in live:
            for reason in verify(held, clauses, fn(held, clauses)):
                fails[reason] = fails.get(reason, 0) + 1
        rows[name] = fails

    print("=" * 72)
    print(f"F2 gate -- {len(live)} satisfiable instances of {len(instances)}")
    for n, f in rows.items():
        print(f"  {n:12s} {'PASS' if not f else f}")

    ok = (not rows["correct"] and rows["M-overcite"] and rows["M-undercite"]
          and set(rows["M-overcite"]) != set(rows["M-undercite"]))
    print(f"\n  opposite failure modes: "
          f"{set(rows['M-overcite'])} vs {set(rows['M-undercite'])} -> {ok}")

    # the decisive part
    costs = [cost_of_self_verification(h, c) for h, c in live]
    bf = [brute_force_minimal(h, c)[1] for h, c in live[:50]]
    print("\n  SELF-VERIFICATION COST (the number that decides this)")
    print(f"    subset tests to prove your own proof minimal : "
          f"min={min(costs)} median={sorted(costs)[len(costs)//2]} max={max(costs)}")
    print(f"    ops to BRUTE FORCE a guaranteed-minimal proof: "
          f"min={min(bf)} median={sorted(bf)[len(bf)//2]} max={max(bf)}")
    bf_correct = sum(1 for h, c in live[:50]
                     if not verify(h, c, brute_force_minimal(h, c)[0]))
    print(f"    brute-force proofs that verify clean         : {bf_correct}/50")
    print("\n  VERDICT:", "mutants split, but self-check is trivial -> F2 DIES"
          if ok and max(costs) < 10_000 else "inspect")
    return 0


if __name__ == "__main__":
    sys.exit(main())
