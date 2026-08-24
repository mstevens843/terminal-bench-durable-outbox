"""Reference implementation of spec/SEMANTICS.md + spec/providers.md.

Correct by construction, and the grader for every baseline and agent run.
No provider here is any public API; the schemas are local (see spec/providers.md).
"""

from __future__ import annotations

import json
import re
from fractions import Fraction

# --- outcome lattice (section 2) -------------------------------------------
PASS, FAIL, ABSTAIN, ERROR = 0, 1, 2, 3
NAMES = {PASS: "PASS", FAIL: "FAIL", ABSTAIN: "ABSTAIN", ERROR: "ERROR"}
CALL = {"pass": PASS, "fail": FAIL, "withhold": ABSTAIN}

STRUCTURED, NARRATIVE = 1, 0
TERMINAL, PROVISIONAL = 1, 0
GATE, MODEL = 1, 0

UNKNOWN = None
WORD = re.compile(r"\b(pass|fail|withhold)\b", re.IGNORECASE)


def join_outcome(a, b):
    return max(a, b)


def join_conf(a, b):
    if a is UNKNOWN or b is UNKNOWN:
        return UNKNOWN
    return min(a, b)


class Atom:
    __slots__ = ("outcome", "conf", "channel", "phase", "authority", "seq")

    def __init__(self, outcome, conf, channel, phase, authority, seq):
        self.outcome = outcome
        self.conf = conf
        self.channel = channel
        self.phase = phase
        self.authority = authority
        self.seq = seq

    def dims(self):
        return (self.channel, self.phase, self.authority)

    def dominates(self, other):
        a, b = self.dims(), other.dims()
        return all(x >= y for x, y in zip(a, b)) and a != b


# --- payload decoding (shared across all three providers) -------------------

def read_conf(obj):
    """`null` and absent both mean UNKNOWN (section 6)."""
    if "confidence" not in obj:
        return UNKNOWN
    v = obj["confidence"]
    if v is None or isinstance(v, bool):
        return UNKNOWN
    if isinstance(v, (int, float)):
        return Fraction(str(v))
    return UNKNOWN


def evidence_raise(obj):
    """Four-valued evidence (section 7) -> the outcome this atom is joined with."""
    if "evidence" not in obj:
        return ERROR                 # NOT_CHECKED
    v = obj["evidence"]
    if v is None:
        return ABSTAIN               # CHECKED_UNAVAILABLE
    return PASS                      # CHECKED_PRESENT or CHECKED_EMPTY: identity


def structured_atom(obj, phase, authority, seq):
    """Build a STRUCTURED atom from a decoded payload object, or None."""
    call = obj.get("call")
    if not isinstance(call, str) or call.lower() not in CALL:
        return None
    outcome = join_outcome(CALL[call.lower()], evidence_raise(obj))
    return Atom(outcome, read_conf(obj), STRUCTURED, phase, authority, seq)


def narrative_atom(body, phase, authority, seq):
    """First whole word of pass/fail/withhold; no confidence, no evidence."""
    if not isinstance(body, str):
        return None
    m = WORD.search(body)
    if not m:
        return None
    return Atom(CALL[m.group(1).lower()], UNKNOWN, NARRATIVE, phase, authority, seq)


def decode_payload_string(text):
    if not isinstance(text, str):
        return None
    try:
        obj = json.loads(text)
    except Exception:
        return None
    return obj if isinstance(obj, dict) else None


def auth_of(rec):
    return GATE if rec.get("adjudicated") is True else MODEL


# --- providers --------------------------------------------------------------

def parse_arbor(doc):
    atoms, empty_prov = [], False
    for seq, fr in enumerate(doc.get("frames", [])):
        if not isinstance(fr, dict):
            continue
        kind = fr.get("kind")
        auth = auth_of(fr)
        promoted = fr.get("promoted") is True
        if kind == "note":
            a = narrative_atom(fr.get("body"), PROVISIONAL, auth, seq)
            if a:
                atoms.append((a, promoted))
        elif kind == "assay":
            obj = decode_payload_string(fr.get("payload"))
            if obj is None:
                continue
            phase = TERMINAL if fr.get("settled") is True else PROVISIONAL
            a = structured_atom(obj, phase, auth, seq)
            if a:
                atoms.append((a, promoted))
        elif kind == "seal":
            st = fr.get("state")
            if st == "shorn":
                atoms.append((Atom(ERROR, UNKNOWN, STRUCTURED, TERMINAL, MODEL, seq), False))
            elif st == "walled":
                atoms.append((Atom(ABSTAIN, UNKNOWN, STRUCTURED, TERMINAL, MODEL, seq), False))
    return atoms, empty_prov


def parse_bridle(doc):
    turns = doc.get("turns", [])
    slots = {}
    order = []
    halt_atoms = []
    for seq, tn in enumerate(turns):
        if not isinstance(tn, dict):
            continue
        halt = tn.get("halt")
        if halt == "cap":
            halt_atoms.append((Atom(ERROR, UNKNOWN, STRUCTURED, TERMINAL, MODEL, seq), False))
        elif halt in ("decline", "stopped"):
            halt_atoms.append((Atom(ABSTAIN, UNKNOWN, STRUCTURED, TERMINAL, MODEL, seq), False))
        slot = tn.get("slot")
        if slot is None:
            continue
        if slot not in slots:
            slots[slot] = {"chunk": "", "say": "", "seq": seq, "sealed": False,
                           "auth": MODEL, "promoted": False}
            order.append(slot)
        s = slots[slot]
        add = tn.get("add") if isinstance(tn.get("add"), dict) else {}
        act = add.get("act") if isinstance(add.get("act"), dict) else {}
        if isinstance(act.get("chunk"), str):
            s["chunk"] += act["chunk"]
        if isinstance(add.get("say"), str):
            s["say"] += add["say"]
        s["seq"] = seq                      # last contributing turn
        if tn.get("sealed") is True:
            s["sealed"] = True
        if auth_of(tn) == GATE:
            s["auth"] = GATE
        if tn.get("promoted") is True:
            s["promoted"] = True

    atoms = []
    for slot in order:
        s = slots[slot]
        phase = TERMINAL if s["sealed"] else PROVISIONAL
        if s["chunk"]:
            obj = decode_payload_string(s["chunk"])
            if obj is not None:
                a = structured_atom(obj, phase, s["auth"], s["seq"])
                if a:
                    atoms.append((a, s["promoted"]))
        if s["say"]:
            a = narrative_atom(s["say"], phase, s["auth"], s["seq"])
            if a:
                atoms.append((a, s["promoted"]))
    return atoms + halt_atoms, False


def parse_cresset(doc):
    branches = doc.get("branches", [])
    if not isinstance(branches, list) or len(branches) == 0:
        return [(Atom(ABSTAIN, UNKNOWN, STRUCTURED, TERMINAL, MODEL, -1), False)], True
    br = branches[0] if isinstance(branches[0], dict) else {}
    atoms = []
    for seq, sg in enumerate(br.get("segments", [])):
        if not isinstance(sg, dict):
            continue
        auth = auth_of(sg)
        promoted = sg.get("promoted") is True
        if sg.get("mused") is True:
            continue                                   # reasoning, never an answer
        if isinstance(sg.get("invoke"), dict):
            inv = sg["invoke"]
            fields = inv.get("fields")
            if not isinstance(fields, dict):
                continue
            phase = TERMINAL if inv.get("fixed") is True else PROVISIONAL
            a = structured_atom(fields, phase, auth, seq)
            if a:
                atoms.append((a, promoted))
        elif "text" in sg:
            a = narrative_atom(sg.get("text"), PROVISIONAL, auth, seq)
            if a:
                atoms.append((a, promoted))
    stop = br.get("stop")
    n = len(br.get("segments", []))
    if stop == "ceiling":
        atoms.append((Atom(ERROR, UNKNOWN, STRUCTURED, TERMINAL, MODEL, n), False))
    elif stop == "void":
        atoms.append((Atom(ABSTAIN, UNKNOWN, STRUCTURED, TERMINAL, MODEL, n), False))
    return atoms, False


PARSERS = {"arbor": parse_arbor, "bridle": parse_bridle, "cresset": parse_cresset}


# --- resolution (section 9) -------------------------------------------------

def resolve(doc):
    parser = PARSERS.get(doc.get("provider"))
    if parser is None:
        return {"outcome": "ERROR", "confidence": "UNKNOWN", "provenance": []}
    pairs, empty_prov = parser(doc)

    # step 2: promotion re-tags authority only (section 8)
    atoms = []
    for a, promoted in pairs:
        if promoted and a.phase == TERMINAL and a.channel == STRUCTURED and a.authority == MODEL:
            a.authority = GATE
        atoms.append(a)

    # step 3: discard dominated
    kept = [y for y in atoms if not any(x.dominates(y) for x in atoms)]

    # step 4: supersession among identical positions
    best = {}
    for a in kept:
        d = a.dims()
        if d not in best or a.seq > best[d].seq:
            best[d] = a
    retained = sorted(best.values(), key=lambda a: a.seq)

    if not retained:
        return {"outcome": "ERROR", "confidence": "UNKNOWN", "provenance": []}

    out = PASS
    conf = None
    first = True
    for a in retained:
        out = join_outcome(out, a.outcome)
        conf = a.conf if first else join_conf(conf, a.conf)
        first = False

    prov = [] if empty_prov else [a.seq for a in retained]
    return {"outcome": NAMES[out],
            "confidence": "UNKNOWN" if conf is UNKNOWN else str(conf),
            "provenance": prov}
