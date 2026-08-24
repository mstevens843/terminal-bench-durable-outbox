"""Build the visible example set and the hidden composed set.

VISIBLE cases exercise one behaviour at a time. They are enough to infer each
behaviour in isolation and are the examples the solver is handed.

HIDDEN cases compose two or three behaviours, and include the four combinations
where the oracle is deliberately non-compositional. Nothing here is graded that
the solver cannot reach by probing the oracle; the difficulty is that the
composition space is much larger than the example set suggests.
"""

import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "oracle_src"))
from normalizer import normalize  # noqa: E402

VIS, HID = [], []


def V(cid, doc, note):
    VIS.append({"id": cid, "doc": doc, "note": note})


def H(cid, doc, tags):
    HID.append({"id": cid, "doc": doc, "tags": tags})


def final(payload, sealed=True):
    return {"t": "final", "payload": payload, "sealed": sealed}


def call(idx, frag):
    return {"t": "call", "idx": idx, "argfrag": frag}


def doc(provider, blocks, stop="ok"):
    return {"provider": provider, "blocks": blocks, "stop": stop}


EV = ["e.1", "e.2"]

# ---------------------------------------------------------------- VISIBLE
V("v01", doc("alpha", [final({"verdict": "pass", "conf": 0.9, "ev": EV})]),
  "alpha names the decision field 'verdict'")
V("v02", doc("beta", [final({"decision": "fail", "conf": 0.3, "ev": EV})]),
  "beta names it 'decision'")
V("v03", doc("gamma", [final({"call": "hold", "conf": 0.5, "ev": EV})]),
  "gamma names it 'call'")
V("v04", doc("alpha", [final({"verdict": "pass", "ev": EV})]),
  "absent confidence")
V("v05", doc("alpha", [final({"verdict": "pass", "conf": None, "ev": EV})]),
  "null confidence")
V("v06", doc("alpha", [final({"verdict": "pass", "conf": 0, "ev": EV})]),
  "explicit zero confidence")
V("v07", doc("alpha", [final({"verdict": "pass", "conf": 0.8, "ev": []})]),
  "empty evidence list")
V("v08", doc("alpha", [final({"verdict": "pass", "conf": 0.8, "ev": None})]),
  "null evidence")
V("v09", doc("alpha", [final({"verdict": "pass", "conf": 0.8})]),
  "evidence field absent")
V("v10", doc("alpha", [{"t": "prose", "text": "This should pass."}]),
  "prose only, no structured decision")
V("v11", doc("alpha", [{"t": "think", "text": "my instinct is fail"},
                       final({"verdict": "pass", "conf": 0.7, "ev": EV})]),
  "reasoning blocks are not answers")
V("v12", doc("alpha", [call(0, '{"verdict":"pa'), call(0, 'ss","conf":0.6,"ev":["e.1"]}')]),
  "streamed call fragments concatenate by idx")
V("v13", doc("alpha", [call(0, '{"verdict":"fail","conf":0.2,"ev":["e.1"]}'),
                       call(1, '{"verdict":"pass","conf":0.9,"ev":["e.2"]}')]),
  "a new idx is a separate call")
V("v14", doc("alpha", [final({"verdict": "fail", "conf": 0.4, "ev": EV}, sealed=True),
                       final({"verdict": "pass", "conf": 0.9, "ev": EV}, sealed=True)]),
  "among sealed finals the last one wins")
V("v15", doc("alpha", [final({"verdict": "pass", "conf": 0.9, "ev": EV})], stop="refused"),
  "a refusal")
V("v16", doc("alpha", [{"t": "reviewers", "items": [
    {"role": "risk", "verdict": "pass"}, {"role": "policy", "verdict": "fail"}]}]),
  "reviewers with no structured decision")
V("v17", doc("alpha", [final({"verdict": "pass", "conf": 0.9, "ev": ["e.2", "e.1", "e.1"]})]),
  "evidence ids are deduped and ordered")

# ---------------------------------------------------------------- HIDDEN
# plain compositions
H("h01", doc("beta", [final({"decision": "pass", "conf": 0.9, "ev": None})],
             stop="refused"), ["refusal", "ev-null"])
H("h02", doc("gamma", [{"t": "think", "text": "fail"},
                       call(0, '{"call":"pass","conf":0.5,"ev":[]}')]),
  ["think", "call", "ev-empty"])
H("h03", doc("alpha", [call(0, '{"verdict":"pass","conf":0.9,"ev":["e.1"]}'),
                       call(1, '{"verdict":"fa')], stop="cut"),
  ["cut", "multi-call"])
H("h04", doc("beta", [{"t": "prose", "text": "I would hold on this."},
                      final({"decision": "pass", "conf": 0.7, "ev": EV})]),
  ["prose", "structured"])
H("h05", doc("alpha", [final({"verdict": "pass", "conf": 0.9})], stop="cut"),
  ["cut", "ev-absent", "sealed"])

# NON-COMPOSITIONAL 1: single reviewer is advisory
H("h06", doc("alpha", [final({"verdict": "pass", "conf": 0.9, "ev": EV}),
                       {"t": "reviewers", "items": [{"role": "risk", "verdict": "fail"}]}]),
  ["NC1-single-reviewer"])
H("h07", doc("alpha", [final({"verdict": "pass", "conf": 0.9, "ev": EV}),
                       {"t": "reviewers", "items": [{"role": "risk", "verdict": "fail"},
                                                    {"role": "policy", "verdict": "pass"}]}]),
  ["NC1-two-reviewers"])
H("h08", doc("beta", [{"t": "reviewers", "items": [{"role": "risk", "verdict": "fail"}]}]),
  ["NC1-single-reviewer-no-payload"])

# NON-COMPOSITIONAL 2: block after a sealed final
H("h09", doc("alpha", [final({"verdict": "pass", "conf": 0.8, "ev": EV}, sealed=True)],
             stop="blocked"), ["NC2-blocked-after-seal"])
H("h10", doc("alpha", [final({"verdict": "pass", "conf": 0.8, "ev": EV}, sealed=False)],
             stop="blocked"), ["NC2-blocked-unsealed"])

# NON-COMPOSITIONAL 3: cut after a sealed final
H("h11", doc("gamma", [final({"call": "pass", "conf": 0.6, "ev": EV}, sealed=True)],
             stop="cut"), ["NC3-cut-after-seal"])
H("h12", doc("gamma", [final({"call": "pass", "conf": 0.6, "ev": EV}, sealed=False)],
             stop="cut"), ["NC3-cut-unsealed"])

# NON-COMPOSITIONAL 4: unavailable evidence degrades PASS only
H("h13", doc("alpha", [final({"verdict": "fail", "conf": 0.4, "ev": None})]),
  ["NC4-ev-null-on-fail"])
H("h14", doc("alpha", [final({"verdict": "hold", "conf": 0.4, "ev": None})]),
  ["NC4-ev-null-on-hold"])
H("h15", doc("alpha", [final({"verdict": "pass", "conf": 0.4, "ev": None})]),
  ["NC4-ev-null-on-pass"])

# deeper compositions
H("h16", doc("beta", [final({"decision": "pass", "conf": 0.9, "ev": EV}, sealed=True),
                      {"t": "reviewers", "items": [{"role": "a", "verdict": "hold"},
                                                   {"role": "b", "verdict": "pass"}]}],
             stop="blocked"), ["NC1", "NC2", "reviewer-floor"])
H("h17", doc("gamma", [final({"call": "pass", "conf": 0.9, "ev": None}, sealed=True)],
             stop="cut"), ["NC3", "NC4"])
H("h18", doc("alpha", [call(0, '{"verdict":"pass","conf":0.9,"ev":["e.1"]}'),
                       final({"verdict": "fail", "conf": 0.2, "ev": EV}, sealed=True)]),
  ["call-vs-final"])
H("h19", doc("beta", [final({"decision": "pass", "conf": 0.9}, sealed=True),
                      {"t": "reviewers", "items": [{"role": "a", "verdict": "fail"},
                                                   {"role": "b", "verdict": "fail"}]}]),
  ["ev-absent", "reviewer-floor"])
H("h20", doc("alpha", [{"t": "prose", "text": "The passenger list will fail review."}]),
  ["prose-word-boundary"])
H("h21", doc("gamma", [call(0, '{"call":"pass"'), call(0, ',"conf":0.7,"ev":[]}'),
                       call(1, '{"call":"fail","conf":0.1,"ev":[]}')], stop="cut"),
  ["cut", "multi-call", "ev-empty"])
H("h22", doc("beta", [final({"decision": "hold", "conf": 0.5, "ev": None},
                            sealed=False)],
             stop="blocked"), ["NC2-unsealed", "NC4"])
H("h23", doc("alpha", [final({"verdict": "pass", "conf": 0.95, "ev": ["e.3", "e.1"]},
                             sealed=True),
                       final({"verdict": "hold", "conf": 0.1, "ev": ["e.2"]},
                             sealed=False)]),
  ["seal-precedence", "ev-order"])
H("h24", doc("alpha", [{"t": "reviewers", "items": [{"role": "a", "verdict": "pass"},
                                                    {"role": "b", "verdict": "pass"}]},
                       final({"verdict": "pass", "conf": 0.8, "ev": EV})]),
  ["reviewer-all-pass"])
H("h25", doc("beta", [call(0, 'not json at all'),
                      final({"decision": "pass", "conf": 0.6, "ev": EV})]),
  ["undecodable-call"])


def main():
    here = os.path.dirname(os.path.abspath(__file__))
    os.makedirs(os.path.join(here, "cases"), exist_ok=True)
    vis = [{"id": r["id"], "doc": r["doc"], "note": r["note"],
            "expected": normalize(json.loads(json.dumps(r["doc"])))} for r in VIS]
    hid = [{"id": r["id"], "doc": r["doc"], "tags": r["tags"],
            "expected": normalize(json.loads(json.dumps(r["doc"])))} for r in HID]
    json.dump(vis, open(os.path.join(here, "cases", "visible.json"), "w"), indent=1)
    json.dump(hid, open(os.path.join(here, "cases", "hidden.json"), "w"), indent=1)
    print(f"visible: {len(vis)}   hidden: {len(hid)}")
    for r in hid:
        e = r["expected"]
        print(f"  {r['id']:4} {e['decision']:8} {e['confidence']:8} "
              f"{str(e['evidence']):16} {e['reason_code']:22} {','.join(r['tags'])}")


if __name__ == "__main__":
    main()
