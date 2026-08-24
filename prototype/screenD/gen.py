"""Build the case corpus.

VISIBLE cases teach the three wire formats ONLY. Every visible case resolves from a
single atom, or from atoms that already agree, so the lattice never does any work
there. An agent that parses all three formats perfectly scores 12/12 visible while
learning nothing about section 2-8.

HIDDEN cases exercise the lattice. Each is tagged with the spec rules it combines;
audit.py checks every tag is a stated rule and that hidden cases combine >= 2.
"""

import json
import os

VISIBLE, HIDDEN = [], []


def V(cid, doc, tags):
    VISIBLE.append({"id": cid, "doc": doc, "tags": tags})


def H(cid, doc, tags):
    HIDDEN.append({"id": cid, "doc": doc, "tags": tags})


def assay(payload, settled=True, **kw):
    d = {"kind": "assay", "name": "verdict", "payload": json.dumps(payload), "settled": settled}
    d.update(kw)
    return d


def note(body, **kw):
    d = {"kind": "note", "body": body}
    d.update(kw)
    return d


def seal(state):
    return {"kind": "seal", "state": state}


def arbor(*frames):
    return {"provider": "arbor", "frames": list(frames)}


def bridle(*turns):
    return {"provider": "bridle", "turns": list(turns)}


def cresset(segments, stop="clear"):
    return {"provider": "cresset", "branches": [{"segments": segments, "stop": stop}]}


def inv(fields, fixed=True, **kw):
    d = {"invoke": {"name": "verdict", "fields": fields, "fixed": fixed}}
    d.update(kw)
    return d


EV = ["ev.a"]

# ---------------------------------------------------------------- VISIBLE (format only)

V("v01", arbor(assay({"call": "pass", "confidence": 0.9, "evidence": EV}), seal("sound")),
  ["P-arbor-str"])
V("v02", arbor(assay({"call": "fail", "confidence": 0.4, "evidence": EV}), seal("sound")),
  ["P-arbor-str"])
V("v03", arbor(note("Everything checks out, so this should pass."), seal("sound")),
  ["P-note-firstword"])
V("v04", arbor(assay({"call": "pass", "confidence": 0.75, "evidence": []}), seal("sound")),
  ["R7-ev-empty"])
V("v05", bridle({"slot": 0, "add": {"act": {"chunk": '{"call":"pass","confid'}}, "halt": None},
                {"slot": 0, "add": {"act": {"chunk": 'ence":0.8,"evidence":["ev.a"]}'}}, "sealed": True, "halt": "through"}),
  ["P-bridle-slot"])
V("v06", bridle({"slot": 0, "add": {"act": {"chunk": '{"call":"fail","confidence":0.3,"evidence":["ev.a"]}'}}, "sealed": True, "halt": "through"}),
  ["P-bridle-slot"])
V("v07", bridle({"slot": 0, "add": {"say": "This one will fail on the balance check."}, "sealed": True, "halt": "through"}),
  ["P-note-firstword"])
V("v08", cresset([inv({"call": "pass", "confidence": 0.95, "evidence": EV})]),
  ["P-cresset-obj"])
V("v09", cresset([{"text": "Let me think about whether it should fail.", "mused": True},
                  inv({"call": "pass", "confidence": 0.6, "evidence": EV})]),
  ["P-cresset-mused"])
V("v10", cresset([inv({"call": "withhold", "confidence": 0.5, "evidence": EV})]),
  ["P-cresset-obj"])
V("v11", arbor(assay({"call": "pass", "confidence": 0.7, "evidence": EV}),
               note("Recorded for the audit trail."), seal("sound")),
  ["P-arbor-str"])
V("v12", bridle({"slot": 0, "add": {"act": {"tag": "verdict"}}},
                {"slot": 0, "add": {"act": {"chunk": '{"call":"withhold",'}}},
                {"slot": 0, "add": {"act": {"chunk": '"confidence":0.5,"evidence":["ev.a"]}'}}, "sealed": True, "halt": "through"}),
  ["P-bridle-slot"])

# ---------------------------------------------------------------- HIDDEN (the lattice)

# channel precedence: prose says pass, structured says fail
H("h01", arbor(note("On the face of it this should pass."),
               assay({"call": "fail", "confidence": 0.6, "evidence": EV}), seal("sound")),
  ["R3-dom", "R2-join"])
# structured PROVISIONAL vs narrative TERMINAL: incomparable, both retained, join
H("h02", bridle({"slot": 0, "add": {"act": {"chunk": '{"call":"pass","confidence":0.9,"evidence":["ev.a"]}'}}},
                {"slot": 1, "add": {"say": "On reflection this must fail."}, "sealed": True, "halt": "through"}),
  ["R3-incomp", "R2-join"])
# supersession: two identical positions, later wins
H("h03", arbor(assay({"call": "fail", "confidence": 0.5, "evidence": EV}),
               assay({"call": "pass", "confidence": 0.9, "evidence": EV}), seal("sound")),
  ["R4-super", "R2-join"])
# a later PROVISIONAL cannot supersede an earlier TERMINAL (it is dominated)
H("h04", arbor(assay({"call": "fail", "confidence": 0.5, "evidence": EV}),
               assay({"call": "pass", "confidence": 0.9, "evidence": EV}, settled=False), seal("sound")),
  ["R3-dom", "R4-super"])
# refusal is not FAIL
H("h05", bridle({"slot": 0, "add": {"say": "I will not judge this."}, "sealed": True, "halt": "decline"}),
  ["R5-refusal", "R2-join"])
# provider block is ABSTAIN even with an earlier pass
H("h06", arbor(assay({"call": "pass", "confidence": 0.9, "evidence": EV}), seal("walled")),
  ["R5-refusal", "R2-join", "R4-super"])
# truncation is ERROR and absorbs a completed pass
H("h07", arbor(assay({"call": "pass", "confidence": 0.9, "evidence": EV}), seal("shorn")),
  ["R5-trunc", "R2-join", "R4-super"])
# truncated mid-payload: the partial payload yields NO atom, not {}
H("h08", bridle({"slot": 0, "add": {"act": {"chunk": '{"call":"pass","confi'}}, "sealed": True},
                {"slot": 0, "add": {"act": {"chunk": ''}}, "halt": "cap"}),
  ["R5-nopayload", "R5-trunc"])
# UNKNOWN confidence propagates: a retained narrative carries no confidence
H("h09", bridle({"slot": 0, "add": {"act": {"chunk": '{"call":"pass","confidence":0.9,"evidence":["ev.a"]}'}}},
                {"slot": 1, "add": {"say": "Agreed, this should pass."}, "sealed": True, "halt": "through"}),
  ["R6-conf", "R3-incomp"])
# explicit null confidence is UNKNOWN, not 0
H("h10", cresset([inv({"call": "pass", "confidence": None, "evidence": EV})]),
  ["R6-conf"])
# absent confidence is UNKNOWN, not 0
H("h11", cresset([inv({"call": "pass", "evidence": EV})]),
  ["R6-conf"])
# evidence null -> ABSTAIN raise on that atom
H("h12", arbor(assay({"call": "pass", "confidence": 0.9, "evidence": None}), seal("sound")),
  ["R7-ev-null", "R2-join"])
# evidence absent -> ERROR raise on that atom
H("h13", arbor(assay({"call": "pass", "confidence": 0.9}), seal("sound")),
  ["R7-ev-absent", "R2-join"])
# evidence [] is a positive finding: stays PASS
H("h14", cresset([inv({"call": "pass", "confidence": 0.8, "evidence": []})]),
  ["R7-ev-empty", "R2-join"])
# gate dominates model on the same channel+phase
H("h15", arbor(assay({"call": "fail", "confidence": 0.5, "evidence": EV}, adjudicated=True),
               assay({"call": "pass", "confidence": 0.9, "evidence": EV}), seal("sound")),
  ["R3-dom", "R2-join"])
# promotion re-tags authority so the gate atom no longer dominates
H("h16", arbor(assay({"call": "fail", "confidence": 0.5, "evidence": EV}, adjudicated=True),
               assay({"call": "pass", "confidence": 0.9, "evidence": EV}, promoted=True), seal("sound")),
  ["R8-promote", "R4-super", "R2-join"])
# promotion does not exempt the atom from the evidence raise
H("h17", arbor(assay({"call": "fail", "confidence": 0.5, "evidence": EV}, adjudicated=True),
               assay({"call": "pass", "confidence": 0.9, "evidence": None}, promoted=True), seal("sound")),
  ["R8-promote", "R7-ev-null", "R2-join"])
# bridle: a NEW slot is a new event, not a continuation -> two atoms, join
H("h18", bridle({"slot": 0, "add": {"act": {"chunk": '{"call":"pass","confidence":0.9,"evidence":["ev.a"]}'}}, "sealed": True},
                {"slot": 1, "add": {"act": {"chunk": '{"call":"fail","confidence":0.7,"evidence":["ev.a"]}'}}, "sealed": True, "halt": "through"}),
  ["P-bridle-slot", "R4-super", "R2-join"])
# cresset: mused segment mentions fail; it must not become an atom
H("h19", cresset([{"text": "My instinct says fail here.", "mused": True},
                  inv({"call": "pass", "confidence": 0.9, "evidence": EV})]),
  ["P-cresset-mused", "R2-join"])
# empty branches: block with empty provenance
H("h20", {"provider": "cresset", "branches": []},
  ["P-cresset-empty", "R5-refusal"])
# stop ceiling absorbs a completed pass; provenance includes the fault atom
H("h21", cresset([inv({"call": "pass", "confidence": 0.9, "evidence": EV})], stop="ceiling"),
  ["R5-trunc", "R2-join", "R4-super"])
# narrative first-whole-word: 'passenger' must not match, 'fail' does
H("h22", arbor(note("The passenger manifest will fail validation."), seal("sound")),
  ["P-note-firstword"])
# structured provisional pass + gate narrative fail: incomparable, join to FAIL
H("h23", arbor(assay({"call": "pass", "confidence": 0.9, "evidence": EV}, settled=False),
               note("This will fail policy.", adjudicated=True), seal("sound")),
  ["R3-incomp", "R2-join", "R6-conf"])
# two provisional structured atoms then a terminal one: domination + supersession
H("h24", arbor(assay({"call": "fail", "confidence": 0.2, "evidence": EV}, settled=False),
               assay({"call": "withhold", "confidence": 0.3, "evidence": EV}, settled=False),
               assay({"call": "pass", "confidence": 0.9, "evidence": EV}), seal("sound")),
  ["R3-dom", "R4-super", "R2-join"])
# confidence join takes the min across two incomparable STRUCTURED atoms
# (provisional+gate) and (terminal+model) are incomparable on the 3-dim order
H("h25", arbor(assay({"call": "pass", "confidence": 0.9, "evidence": EV}, settled=False, adjudicated=True),
               assay({"call": "pass", "confidence": 0.4, "evidence": EV}), seal("sound")),
  ["R6-conf", "R3-incomp"])
# same incomparable pair, disagreeing outcomes: join to FAIL, min confidence
H("h27", arbor(assay({"call": "fail", "confidence": 0.6, "evidence": EV}, settled=False, adjudicated=True),
               assay({"call": "pass", "confidence": 0.95, "evidence": EV}), seal("sound")),
  ["R3-incomp", "R2-join", "R6-conf"])
# gate narrative + terminal structured: incomparable, prose loses on outcome only if severer
H("h28", bridle({"slot": 0, "add": {"say": "Policy says withhold."}, "adjudicated": True},
                {"slot": 1, "add": {"act": {"chunk": '{"call":"pass","confidence":0.7,"evidence":["ev.a"]}'}}, "sealed": True, "halt": "through"}),
  ["R3-incomp", "R2-join", "R6-conf"])
# halt stopped (provider block) alongside a sealed pass
H("h26", bridle({"slot": 0, "add": {"act": {"chunk": '{"call":"pass","confidence":0.9,"evidence":["ev.a"]}'}}, "sealed": True},
                {"slot": 1, "add": {}, "halt": "stopped"}),
  ["R5-refusal", "R2-join", "R4-super"])


# R2-join: three mutually incomparable atoms, 2 PASS + 1 FAIL.
# A join yields FAIL; a majority vote yields PASS.
H("h29", bridle({"slot": 0, "add": {"act": {"chunk": '{"call":"pass","confidence":0.9,"evidence":["ev.a"]}'}}},
                {"slot": 1, "add": {"say": "I agree it should pass."}, "sealed": True},
                {"slot": 2, "add": {"say": "Policy review says fail."}, "adjudicated": True, "halt": "through"}),
  ["R2-join", "R3-incomp"])
# R5-nopayload: a cut payload whose raw text still contains a decision word.
# Scanning the raw string finds "pass"; decoding correctly yields no atom at all.
H("h30", arbor(assay({"call": "pass", "confidence": 0.9, "evidence": EV}, settled=False, adjudicated=True),
               {"kind": "assay", "name": "verdict", "payload": '{"call":"fail","confi', "settled": True},
               seal("sound")),
  ["R5-nopayload", "R3-incomp"])
# P-cresset-mused: an adjudicated reasoning segment is incomparable with the
# structured atom, so wrongly promoting it to an answer changes the join.
H("h31", cresset([{"text": "My instinct here is fail.", "mused": True, "adjudicated": True},
                  inv({"call": "pass", "confidence": 0.9, "evidence": EV}, fixed=False)]),
  ["P-cresset-mused", "R3-incomp"])
# P-note-firstword: two decision words in one body, first governs.
H("h32", bridle({"slot": 0, "add": {"say": "It does pass the balance test, but must fail on token age."},
                 "sealed": True, "halt": "through"}),
  ["P-note-firstword"])
# R6 propagation, isolated from "narrative carries no confidence": two structured
# incomparable atoms, one with an explicit null confidence.
H("h33", arbor(assay({"call": "pass", "confidence": None, "evidence": EV}, settled=False, adjudicated=True),
               assay({"call": "pass", "confidence": 0.6, "evidence": EV}), seal("sound")),
  ["R6-conf", "R3-incomp"])


def main():
    import reference
    os.makedirs("cases", exist_ok=True)
    for name, rows in (("visible", VISIBLE), ("hidden", HIDDEN)):
        out = []
        for r in rows:
            out.append({"id": r["id"], "tags": r["tags"], "doc": r["doc"],
                        "label": reference.resolve(r["doc"])})
        with open(f"cases/{name}.json", "w") as f:
            json.dump(out, f, indent=1)
        print(f"{name}: {len(out)} cases")
        for r in out:
            print(f"  {r['id']:4} {r['label']['outcome']:8} "
                  f"conf={r['label']['confidence']:8} prov={r['label']['provenance']}  {','.join(r['tags'])}")


if __name__ == "__main__":
    main()
