"""One mutant per stated rule: an engine that gets exactly that rule wrong, in the
direction a competent implementer would plausibly get it wrong.

A rule is HIDDEN-ONLY when its mutant is indistinguishable from the reference on the
visible set and distinguishable on the hidden set. Hidden-only rules are the ones an
agent can get wrong while its self-check on the shipped fixtures stays green. The
count of hidden-only rules is the honest N in p**N.
"""

from __future__ import annotations

import json
import re
from fractions import Fraction

import reference as R

MUTANTS = {}


def mutant(name, desc):
    def deco(fn):
        MUTANTS[name] = (desc, fn)
        return fn
    return deco


def _atoms(doc):
    parser = R.PARSERS.get(doc.get("provider"))
    if parser is None:
        return None, False
    return parser(doc)


def _finish(retained, empty_prov):
    if not retained:
        return {"outcome": "ERROR", "confidence": "UNKNOWN", "provenance": []}
    out, conf, first = R.PASS, None, True
    for a in retained:
        out = R.join_outcome(out, a.outcome)
        conf = a.conf if first else R.join_conf(conf, a.conf)
        first = False
    return {"outcome": R.NAMES[out],
            "confidence": "UNKNOWN" if conf is R.UNKNOWN else str(conf),
            "provenance": [] if empty_prov else [a.seq for a in retained]}


def _pipeline(doc, promote=True, dominate=True, supersede=True):
    pairs, empty_prov = _atoms(doc)
    if pairs is None:
        return {"outcome": "ERROR", "confidence": "UNKNOWN", "provenance": []}
    atoms = []
    for a, pr in pairs:
        if promote and pr and a.phase == R.TERMINAL and a.channel == R.STRUCTURED and a.authority == R.MODEL:
            a.authority = R.GATE
        atoms.append(a)
    kept = [y for y in atoms if not any(x.dominates(y) for x in atoms)] if dominate else list(atoms)
    if supersede:
        best = {}
        for a in kept:
            d = a.dims()
            if d not in best or a.seq > best[d].seq:
                best[d] = a
        kept = list(best.values())
    return _finish(sorted(kept, key=lambda a: a.seq), empty_prov)


# ---- resolution-stage mutants ---------------------------------------------

@mutant("R2-join", "majority vote over outcomes instead of the severity join")
def m_vote(doc):
    pairs, empty_prov = _atoms(doc)
    if pairs is None:
        return {"outcome": "ERROR", "confidence": "UNKNOWN", "provenance": []}
    atoms = []
    for a, pr in pairs:
        if pr and a.phase == R.TERMINAL and a.channel == R.STRUCTURED and a.authority == R.MODEL:
            a.authority = R.GATE
        atoms.append(a)
    kept = [y for y in atoms if not any(x.dominates(y) for x in atoms)]
    best = {}
    for a in kept:
        d = a.dims()
        if d not in best or a.seq > best[d].seq:
            best[d] = a
    retained = sorted(best.values(), key=lambda a: a.seq)
    if not retained:
        return {"outcome": "ERROR", "confidence": "UNKNOWN", "provenance": []}
    counts = {}
    for a in retained:
        counts[a.outcome] = counts.get(a.outcome, 0) + 1
    win = max(counts, key=lambda o: (counts[o], o))
    conf, first = None, True
    for a in retained:
        conf = a.conf if first else R.join_conf(conf, a.conf)
        first = False
    return {"outcome": R.NAMES[win],
            "confidence": "UNKNOWN" if conf is R.UNKNOWN else str(conf),
            "provenance": [] if empty_prov else [a.seq for a in retained]}


@mutant("R3-dom", "no domination: every atom enters the join")
def m_nodom(doc):
    return _pipeline(doc, dominate=False)


@mutant("R4-super", "no supersession: duplicate positions all join")
def m_nosuper(doc):
    return _pipeline(doc, supersede=False)


@mutant("R8-promote", "ignore the promotion clause")
def m_nopromote(doc):
    return _pipeline(doc, promote=False)


# ---- parse-stage mutants (patch reference primitives) ----------------------

def _with(patches, doc):
    saved = {k: getattr(R, k) for k in patches}
    try:
        for k, v in patches.items():
            setattr(R, k, v)
        return R.resolve(json.loads(json.dumps(doc)))
    finally:
        for k, v in saved.items():
            setattr(R, k, v)


@mutant("R5-refusal", "a refusal or provider block is read as FAIL")
def m_refusal(doc):
    def parse_arbor(d):
        atoms, _ = [], False
        for seq, fr in enumerate(d.get("frames", [])):
            if fr.get("kind") == "seal" and fr.get("state") == "walled":
                atoms.append((R.Atom(R.FAIL, R.UNKNOWN, R.STRUCTURED, R.TERMINAL, R.MODEL, seq), False))
        base, _ = R.parse_arbor(d)
        return [p for p in base if not (p[0].outcome == R.ABSTAIN and p[0].conf is R.UNKNOWN
                                        and p[0].dims() == (R.STRUCTURED, R.TERMINAL, R.MODEL))] + atoms, False
    return _demote_abstain_faults(doc)


def _demote_abstain_faults(doc):
    """Every fault atom the spec puts at ABSTAIN becomes FAIL instead."""
    pairs, empty_prov = _atoms(doc)
    if pairs is None:
        return {"outcome": "ERROR", "confidence": "UNKNOWN", "provenance": []}
    fault_seqs = _fault_seqs(doc, kinds=("abstain",))
    atoms = []
    for a, pr in pairs:
        if a.seq in fault_seqs and a.conf is R.UNKNOWN and a.outcome == R.ABSTAIN:
            a.outcome = R.FAIL
        if pr and a.phase == R.TERMINAL and a.channel == R.STRUCTURED and a.authority == R.MODEL:
            a.authority = R.GATE
        atoms.append(a)
    kept = [y for y in atoms if not any(x.dominates(y) for x in atoms)]
    best = {}
    for a in kept:
        d = a.dims()
        if d not in best or a.seq > best[d].seq:
            best[d] = a
    return _finish(sorted(best.values(), key=lambda a: a.seq), empty_prov)


def _fault_seqs(doc, kinds):
    """seq indices of transport-level fault markers, by kind."""
    out = set()
    p = doc.get("provider")
    if p == "arbor":
        for seq, fr in enumerate(doc.get("frames", [])):
            if fr.get("kind") == "seal":
                st = fr.get("state")
                if "abstain" in kinds and st == "walled":
                    out.add(seq)
                if "error" in kinds and st == "shorn":
                    out.add(seq)
    elif p == "bridle":
        for seq, tn in enumerate(doc.get("turns", [])):
            h = tn.get("halt")
            if "abstain" in kinds and h in ("decline", "stopped"):
                out.add(seq)
            if "error" in kinds and h == "cap":
                out.add(seq)
    elif p == "cresset":
        brs = doc.get("branches") or []
        if not brs:
            if "abstain" in kinds:
                out.add(-1)
        else:
            n = len(brs[0].get("segments", []))
            st = brs[0].get("stop")
            if "abstain" in kinds and st == "void":
                out.add(n)
            if "error" in kinds and st == "ceiling":
                out.add(n)
    return out


@mutant("R5-trunc", "truncation is not a fault: the parsed atoms stand")
def m_trunc(doc):
    pairs, empty_prov = _atoms(doc)
    if pairs is None:
        return {"outcome": "ERROR", "confidence": "UNKNOWN", "provenance": []}
    fs = _fault_seqs(doc, kinds=("error",))
    pairs = [p for p in pairs if not (p[0].seq in fs and p[0].outcome == R.ERROR)]
    atoms = []
    for a, pr in pairs:
        if pr and a.phase == R.TERMINAL and a.channel == R.STRUCTURED and a.authority == R.MODEL:
            a.authority = R.GATE
        atoms.append(a)
    kept = [y for y in atoms if not any(x.dominates(y) for x in atoms)]
    best = {}
    for a in kept:
        d = a.dims()
        if d not in best or a.seq > best[d].seq:
            best[d] = a
    return _finish(sorted(best.values(), key=lambda a: a.seq), empty_prov)


@mutant("R5-nopayload", "an undecodable payload is salvaged by scanning its raw text")
def m_payload(doc):
    def decode(text):
        if not isinstance(text, str):
            return None
        try:
            obj = json.loads(text)
        except Exception:
            m = re.search(r'"call"\s*:\s*"(pass|fail|withhold)"', text)
            return {"call": m.group(1), "evidence": []} if m else {}
        return obj if isinstance(obj, dict) else {}
    return _with({"decode_payload_string": decode}, doc)


@mutant("R6-conf-prop", "the join keeps a known confidence instead of propagating UNKNOWN")
def m_conf_prop(doc):
    def join_conf(a, b):
        if a is R.UNKNOWN:
            return b
        if b is R.UNKNOWN:
            return a
        return min(a, b)
    return _with({"join_conf": join_conf}, doc)


@mutant("R6-conf-read", "UNKNOWN confidence is read as 0")
def m_conf(doc):
    def read_conf(obj):
        if "confidence" not in obj:
            return Fraction(0)
        v = obj["confidence"]
        if v is None or isinstance(v, bool):
            return Fraction(0)
        if isinstance(v, (int, float)):
            return Fraction(str(v))
        return Fraction(0)
    def narrative_atom(body, phase, authority, seq):
        if not isinstance(body, str):
            return None
        m = R.WORD.search(body)
        if not m:
            return None
        return R.Atom(R.CALL[m.group(1).lower()], Fraction(0), R.NARRATIVE, phase, authority, seq)
    return _with({"read_conf": read_conf, "narrative_atom": narrative_atom}, doc)


@mutant("R7-ev", "evidence is ignored: all four forms treated alike")
def m_ev(doc):
    return _with({"evidence_raise": lambda obj: R.PASS}, doc)


@mutant("P-note-firstword", "narrative reads the LAST matching word, not the first")
def m_lastword(doc):
    def narrative_atom(body, phase, authority, seq):
        if not isinstance(body, str):
            return None
        ms = list(R.WORD.finditer(body))
        if not ms:
            return None
        return R.Atom(R.CALL[ms[-1].group(1).lower()], R.UNKNOWN, R.NARRATIVE, phase, authority, seq)
    return _with({"narrative_atom": narrative_atom}, doc)


@mutant("P-cresset-mused", "reasoning segments are read as answers")
def m_mused(doc):
    if doc.get("provider") != "cresset":
        return R.resolve(doc)
    d = json.loads(json.dumps(doc))
    for br in d.get("branches", []):
        for sg in br.get("segments", []):
            sg.pop("mused", None)
    return R.resolve(d)


@mutant("P-bridle-slot", "all turns merged into one slot regardless of index")
def m_slot(doc):
    if doc.get("provider") != "bridle":
        return R.resolve(doc)
    d = json.loads(json.dumps(doc))
    for tn in d.get("turns", []):
        if "slot" in tn:
            tn["slot"] = 0
    return R.resolve(d)


@mutant("P-cresset-empty", "empty branches read as an error, not a block")
def m_empty(doc):
    if doc.get("provider") == "cresset" and not (doc.get("branches") or []):
        return {"outcome": "ERROR", "confidence": "UNKNOWN", "provenance": []}
    return R.resolve(doc)
