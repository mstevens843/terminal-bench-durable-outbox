"""Two baselines, per Step-0 gate 5.

NAIVE  - the 15-line "find the decision field, majority vote" attempt.
SMART  - a competent engineer who parses all three wire formats correctly and then
         applies the instincts the spec contradicts: severity floor without the
         3-dimension order, refusal treated as FAIL, missing confidence as 0.0,
         evidence ignored, no supersession.
"""

import json
import re
from fractions import Fraction

CALL = {"pass": "PASS", "fail": "FAIL", "withhold": "ABSTAIN"}
RANK = {"PASS": 0, "FAIL": 1, "ABSTAIN": 2, "ERROR": 3}
WORD = re.compile(r"\b(pass|fail|withhold)\b", re.IGNORECASE)


# ------------------------------------------------------------------ NAIVE
def naive(doc):
    calls, confs, prov = [], [], []
    def walk(v, path):
        if isinstance(v, dict):
            if isinstance(v.get("call"), str) and v["call"].lower() in CALL:
                calls.append(CALL[v["call"].lower()])
                c = v.get("confidence")
                confs.append(Fraction(str(c)) if isinstance(c, (int, float)) and not isinstance(c, bool) else Fraction(0))
            for k, x in v.items():
                walk(x, path)
        elif isinstance(v, list):
            for i, x in enumerate(v):
                walk(x, path + [i])
        elif isinstance(v, str):
            try:
                inner = json.loads(v)
                if isinstance(inner, dict):
                    walk(inner, path)
            except Exception:
                pass
    for i, ev in enumerate(doc.get("frames") or doc.get("turns") or []):
        prov.append(i)
        walk(ev, [i])
    if doc.get("provider") == "cresset":
        br = (doc.get("branches") or [{}])[0]
        for i, sg in enumerate(br.get("segments", [])):
            prov.append(i)
            walk(sg, [i])
    if not calls:
        return {"outcome": "ERROR", "confidence": "UNKNOWN", "provenance": []}
    winner = max(set(calls), key=calls.count)
    return {"outcome": winner,
            "confidence": str(confs[0]) if confs else "0",
            "provenance": prov}


# ------------------------------------------------------------------ SMART
def _payload_atoms_arbor(doc):
    out = []
    for seq, fr in enumerate(doc.get("frames", [])):
        k = fr.get("kind")
        if k == "assay":
            try:
                obj = json.loads(fr.get("payload") or "")
            except Exception:
                obj = {}                                   # the classic wrong default
            if isinstance(obj, dict) and obj.get("call") in CALL:
                out.append((CALL[obj["call"]], _conf(obj), seq))
        elif k == "note":
            m = WORD.search(fr.get("body") or "")
            if m:
                out.append((CALL[m.group(1).lower()], None, seq))
        elif k == "seal":
            st = fr.get("state")
            if st == "walled":
                out.append(("FAIL", None, seq))            # refusal read as deny
            elif st == "shorn":
                out.append(("FAIL", None, seq))            # truncation read as deny
    return out


def _payload_atoms_bridle(doc):
    slots, order, out = {}, [], []
    for seq, tn in enumerate(doc.get("turns", [])):
        h = tn.get("halt")
        if h in ("decline", "stopped"):
            out.append(("FAIL", None, seq))
        elif h == "cap":
            out.append(("FAIL", None, seq))
        s = tn.get("slot")
        if s is None:
            continue
        if s not in slots:
            slots[s] = {"chunk": "", "say": "", "seq": seq}
            order.append(s)
        add = tn.get("add") or {}
        act = add.get("act") or {}
        if isinstance(act.get("chunk"), str):
            slots[s]["chunk"] += act["chunk"]
        if isinstance(add.get("say"), str):
            slots[s]["say"] += add["say"]
        slots[s]["seq"] = seq
    for s in order:
        d = slots[s]
        if d["chunk"]:
            try:
                obj = json.loads(d["chunk"])
            except Exception:
                obj = {}
            if isinstance(obj, dict) and obj.get("call") in CALL:
                out.append((CALL[obj["call"]], _conf(obj), d["seq"]))
        if d["say"]:
            m = WORD.search(d["say"])
            if m:
                out.append((CALL[m.group(1).lower()], None, d["seq"]))
    return out


def _payload_atoms_cresset(doc):
    branches = doc.get("branches") or []
    if not branches:
        return [("FAIL", None, 0)]
    br = branches[0]
    out = []
    for seq, sg in enumerate(br.get("segments", [])):
        if sg.get("mused") is True:
            continue
        if isinstance(sg.get("invoke"), dict):
            f = sg["invoke"].get("fields") or {}
            if f.get("call") in CALL:
                out.append((CALL[f["call"]], _conf(f), seq))
        elif "text" in sg:
            m = WORD.search(sg.get("text") or "")
            if m:
                out.append((CALL[m.group(1).lower()], None, seq))
    stop = br.get("stop")
    if stop in ("ceiling", "void"):
        out.append(("FAIL", None, len(br.get("segments", []))))
    return out


def _conf(obj):
    c = obj.get("confidence")
    if isinstance(c, (int, float)) and not isinstance(c, bool):
        return Fraction(str(c))
    return Fraction(0)                                     # UNKNOWN read as zero


def smart(doc):
    p = doc.get("provider")
    atoms = ({"arbor": _payload_atoms_arbor,
              "bridle": _payload_atoms_bridle,
              "cresset": _payload_atoms_cresset}.get(p) or (lambda d: []))(doc)
    if not atoms:
        return {"outcome": "ERROR", "confidence": "UNKNOWN", "provenance": []}
    out = max(atoms, key=lambda a: RANK[a[0]])[0]          # severity floor
    confs = [a[1] for a in atoms if a[1] is not None]
    conf = str(min(confs)) if confs else "0"
    return {"outcome": out, "confidence": conf,
            "provenance": sorted({a[2] for a in atoms})}
