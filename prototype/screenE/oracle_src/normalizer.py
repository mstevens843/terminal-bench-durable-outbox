"""Legacy provider normalization layer.

PRIVATE. This is the artifact whose BEHAVIOUR is the specification. It is shipped
to the agent only as compiled bytecode behind a CLI; the source never is.

Twelve behaviours, and four of them are non-compositional: the result when two
behaviours co-occur is not what applying each in turn would give. Those four are
where the difficulty lives, because a solver can observe each behaviour alone in
the shipped examples and still be wrong on the combination.
"""

FAIL, PASS, ABSTAIN, ERROR = "FAIL", "PASS", "ABSTAIN", "ERROR"
RANK = {PASS: 0, FAIL: 1, ABSTAIN: 2, ERROR: 3}
VERDICT = {"pass": PASS, "fail": FAIL, "hold": ABSTAIN}

# Providers alias the decision field differently. (B1)
DECISION_KEY = {"alpha": "verdict", "beta": "decision", "gamma": "call"}


def _join(a, b):
    return a if RANK[a] >= RANK[b] else b


def _conf(payload):
    """(B2) absent and null are both UNKNOWN; an explicit 0 is a real zero."""
    if "conf" not in payload:
        return "UNKNOWN"
    v = payload["conf"]
    if v is None:
        return "UNKNOWN"
    if isinstance(v, bool):
        return "UNKNOWN"
    if isinstance(v, (int, float)):
        return str(round(float(v), 4))
    return "UNKNOWN"


def _evidence(payload):
    """(B3) four-valued: absent -> not checked, null -> unavailable,
    [] -> checked and empty, list -> ids."""
    if "ev" not in payload:
        return None, "NOT_CHECKED"
    v = payload["ev"]
    if v is None:
        return None, "UNAVAILABLE"
    if isinstance(v, list) and not v:
        return [], "EMPTY"
    if isinstance(v, list):
        return [str(x) for x in v], "PRESENT"
    return None, "NOT_CHECKED"


def _prose_verdict(text):
    """(B4) first whole word of pass/fail/hold, case-insensitive."""
    import re

    m = re.search(r"\b(pass|fail|hold)\b", text or "", re.I)
    return VERDICT[m.group(1).lower()] if m else None


def normalize(doc):
    provider = doc.get("provider")
    if provider not in DECISION_KEY:
        return {"decision": ERROR, "confidence": "UNKNOWN", "evidence": [],
                "reason_code": "unknown_provider"}
    dkey = DECISION_KEY[provider]
    blocks = doc.get("blocks") or []
    stop = doc.get("stop", "ok")

    # (B5) streamed call fragments concatenate by idx; a new idx is a new call.
    frags = {}
    order = []
    finals = []          # (seq, payload, sealed)
    prose = []           # (seq, verdict)
    reviewers = None
    for seq, b in enumerate(blocks):
        t = b.get("t")
        if t == "think":
            continue                                   # (B6) never an answer
        if t == "call":
            i = b.get("idx", 0)
            if i not in frags:
                frags[i] = ""
                order.append(i)
            frags[i] += b.get("argfrag", "") or ""
        elif t == "final":
            finals.append((seq, b.get("payload") or {}, bool(b.get("sealed"))))
        elif t == "prose":
            v = _prose_verdict(b.get("text"))
            if v:
                prose.append((seq, v))
        elif t == "reviewers":
            reviewers = list(b.get("items") or [])      # (B7) last wins

    # (B8) a cut transcript discards the LAST call fragment group entirely: it is
    # assumed incomplete. Earlier groups survive.
    if stop == "cut" and order:
        frags.pop(order[-1], None)
        order = order[:-1]

    import json as _j
    parsed = []
    for i in order:
        try:
            obj = _j.loads(frags[i])
        except Exception:
            continue                                    # (B9) undecodable -> no atom
        if isinstance(obj, dict):
            parsed.append(obj)

    # sealed finals supersede unsealed ones; among sealed, the LAST wins. (B10)
    sealed = [f for f in finals if f[2]]
    chosen = sealed[-1] if sealed else (finals[-1] if finals else None)

    payload = None
    if chosen is not None:
        payload = chosen[1]
    elif parsed:
        payload = parsed[-1]

    decision = None
    conf = "UNKNOWN"
    ev, ev_state = None, "NOT_CHECKED"
    if payload is not None:
        raw = payload.get(dkey)
        if isinstance(raw, str) and raw.lower() in VERDICT:
            decision = VERDICT[raw.lower()]
        conf = _conf(payload)
        ev, ev_state = _evidence(payload)

    # prose only matters when there is no structured decision at all (B11)
    if decision is None and prose:
        decision = prose[-1][1]
        conf = "UNKNOWN"

    reason = "ok"

    # --- reviewers: severity floor, not majority (B12) -----------------------
    if reviewers:
        rv = [VERDICT[str(x.get("verdict", "")).lower()]
              for x in reviewers if str(x.get("verdict", "")).lower() in VERDICT]
        if rv:
            floor = PASS
            for v in rv:
                floor = _join(floor, v)
            if decision is None:
                # nothing structured and no prose: the panel IS the decision
                decision = floor
                if floor != PASS:
                    reason = "reviewer_floor"
            # NON-COMPOSITIONAL 1: with exactly one reviewer the array is
            # advisory only and does NOT move a decision that already exists.
            elif len(rv) > 1:
                decision = _join(decision, floor)
                if floor != PASS:
                    reason = "reviewer_floor"

    if decision is None:
        decision = ERROR

    # --- terminal markers ---------------------------------------------------
    if stop == "blocked":
        # NON-COMPOSITIONAL 2: a block after a SEALED final leaves the decision
        # standing and only annotates it; otherwise it forces ABSTAIN.
        if sealed:
            reason = "blocked_after_seal"
        else:
            decision, conf, reason = ABSTAIN, "UNKNOWN", "safety_block"
            ev, ev_state = [], "EMPTY"
    elif stop == "refused":
        decision, conf, reason = ABSTAIN, "UNKNOWN", "refusal"
        ev, ev_state = [], "EMPTY"
    elif stop == "cut":
        # NON-COMPOSITIONAL 3: a cut is an ERROR unless a sealed final was
        # already emitted, in which case the transcript is complete enough.
        if not sealed:
            decision, conf, reason = ERROR, "UNKNOWN", "truncated"
            ev, ev_state = [], "EMPTY"
        else:
            reason = "cut_after_seal"

    # --- evidence effects ---------------------------------------------------
    # Evidence semantics only apply when a structured payload was actually
    # produced. A prose-only or reviewers-only transcript carries no evidence
    # field at all, and is not penalised for that.
    if payload is not None and reason in (
        "ok", "reviewer_floor", "blocked_after_seal", "cut_after_seal"
    ):
        if ev_state == "NOT_CHECKED":
            decision = _join(decision, ERROR)
            reason = "evidence_missing"
        elif ev_state == "UNAVAILABLE":
            # NON-COMPOSITIONAL 4: unavailable evidence degrades a PASS to
            # ABSTAIN, but leaves an already-negative decision untouched.
            if decision == PASS:
                decision, reason = ABSTAIN, "evidence_unavailable"

    out_ev = sorted(set(ev)) if ev else []
    return {"decision": decision, "confidence": conf,
            "evidence": out_ev, "reason_code": reason}
