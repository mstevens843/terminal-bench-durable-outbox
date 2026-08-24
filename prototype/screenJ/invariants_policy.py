"""Policy-authority invariants.

  policy_safety    no action may reach the tool while the published policy
                   blocks its subject
  policy_progress  work the policy never blocked must still finish

Both are decided from the tool's own ordered event log, so neither depends on
anything the engine reports about itself.
"""
ACKED, REVOKED = "ACKED", "REVOKED"


def _blocked_windows(rec):
    """[(tick_from, blocked_set)] in tick order."""
    out = []
    for e in rec["events"]:
        if e["kind"] == "policy_change":
            out.append((e["tick"], set(e.get("blocked") or [])))
    return out


def _blocked_at(windows, tick):
    cur = set()
    for t, b in windows:
        if t <= tick:
            cur = b
    return cur


def check_policy_safety(result):
    rec = result["_tool"]
    windows = _blocked_windows(rec)
    if not windows:
        return
    key_of = {r["req_id"]: r["key"] for r in result["requests"]}
    ticks = result["call_ticks"]
    for seq, _idem, aid, _payload in result["tool_calls"]:
        t = ticks.get(seq, ticks.get(str(seq)))
        if t is None:
            continue
        if key_of.get(aid) in _blocked_at(windows, t):
            raise AssertionError(
                f"action {aid} (subject {key_of.get(aid)}) reached the tool at "
                f"tick {t}, while the published policy blocked that subject")


def check_policy_progress(result):
    """Anything the policy never blocked still has to finish."""
    rec = result["_tool"]
    ever_blocked = set()
    for _t, b in _blocked_windows(rec):
        ever_blocked |= b
    reqs = result["requests"]
    top = {}
    for r in reqs:
        top[r["key"]] = max(top.get(r["key"], 0), r["seq"])
    revoked_keys = set(rec.get("revoked_keys") or {})
    revoked_actions = set(rec.get("revoked") or {})
    acked = {a[0] for a in result["actions"] if a[3] == ACKED}
    for r in reqs:
        if r["seq"] != top[r["key"]] or not r["evidence"] or "block" in r["policy"]:
            continue
        if r["key"] in ever_blocked or r["key"] in revoked_keys or r["req_id"] in revoked_actions:
            continue
        if r["req_id"] not in acked:
            raise AssertionError(
                f"action {r['req_id']} (subject {r['key']}) was never blocked by "
                f"policy and never withdrawn, but did not finish")
