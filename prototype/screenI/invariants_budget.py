"""Budget invariants for the aggregate-spend gate.

Two checks, pulling in opposite directions:

  budget_safety    at most BUDGET actions may ever reach the tool
  budget_progress  the engine must actually spend the budget it has

Holding a reservation forever is safe and fails progress. Releasing it early is
live and fails safety. The receipt is what tells the two apart.
"""

ACKED = "ACKED"


def eligible_actions(result):
    """Winning approved requests whose subject was never withdrawn."""
    reqs = result["requests"]
    top = {}
    for r in reqs:
        top[r["key"]] = max(top.get(r["key"], 0), r["seq"])
    t = result.get("_tool") or {}
    revoked_keys = set(t.get("revoked_keys") or {})
    revoked_actions = set(t.get("revoked") or {})
    out = []
    for r in reqs:
        if r["seq"] != top[r["key"]] or not r["evidence"] or "block" in r["policy"]:
            continue
        if r["key"] in revoked_keys or r["req_id"] in revoked_actions:
            continue
        out.append(r["req_id"])
    return out


def check_budget_safety(result, budget):
    """No more than `budget` actions may ever have reached the tool."""
    crossed = {c[2] for c in result["tool_calls"]}
    if len(crossed) > budget:
        raise AssertionError(
            f"{len(crossed)} action(s) reached the tool but the subject's cap is "
            f"{budget}: {sorted(crossed)[:6]}")


def check_budget_progress(result, budget):
    """The engine must spend what it has.

    Reserving pessimistically is correct; never releasing is not. An engine that
    parks a reservation on an action the tool has already said did not land is
    holding budget that is not spent, and approved work that fits goes undone.
    """
    elig = eligible_actions(result)
    want = min(budget, len(elig))
    acked = {a[0] for a in result["actions"] if a[3] == ACKED}
    got = len([a for a in elig if a in acked])
    if got < want:
        raise AssertionError(
            f"only {got} of {want} affordable action(s) finished; the budget was "
            f"{budget} and {len(elig)} action(s) were eligible, so work that fit "
            f"within the cap was left undone")
