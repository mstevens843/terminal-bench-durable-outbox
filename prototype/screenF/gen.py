"""Build visible examples and the hidden composed set by running the binary."""

import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ORACLE = os.path.join(HERE, "public", "oracle")

VIS, HID = [], []


def V(cid, ev, note):
    VIS.append({"id": cid, "doc": {"provider": ev[0], "events": ev[1]}, "note": note})


def H(cid, ev, tags):
    HID.append({"id": cid, "doc": {"provider": ev[0], "events": ev[1]}, "tags": tags})


def frag(sid, part):
    return {"k": "frag", "sid": sid, "part": part}


def seal(sid):
    return {"k": "seal", "sid": sid}


def panel(*pairs):
    return {"k": "panel", "items": [{"role": r, "v": v} for r, v in pairs]}


def evid(add=None, drop=None):
    e = {"k": "evid"}
    if add is not None:
        e["add"] = add
    if drop is not None:
        e["drop"] = drop
    return e


def halt(how):
    return {"k": "halt", "how": how}


def say(t):
    return {"k": "say", "text": t}


def mull(t):
    return {"k": "mull", "text": t}


P = lambda d, c=None: json.dumps(
    {"verdict": d, **({"conf": c} if c is not None else {})})
PB = lambda d, c=None: json.dumps(
    {"decision": d, **({"conf": c} if c is not None else {})})
PG = lambda d, c=None: json.dumps(
    {"call": d, **({"conf": c} if c is not None else {})})

E1 = ["e.alpha.1", "e.alpha.2"]

# ------------------------------------------------------------- VISIBLE
V("v01", ("alpha", [frag(1, P("pass", 0.9)), seal(1), evid(add=E1)]),
  "one sealed stream, evidence added")
V("v02", ("beta", [frag(1, PB("fail", 0.3)), seal(1), evid(add=E1)]),
  "beta names the decision field differently")
V("v03", ("gamma", [frag(1, PG("hold", 0.5)), seal(1), evid(add=E1)]),
  "gamma again")
V("v04", ("alpha", [frag(1, '{"verdict":"pa'), frag(1, 'ss","conf":0.7}'),
                    seal(1), evid(add=E1)]),
  "a stream arrives in two fragments")
V("v05", ("alpha", [mull("I think fail"), frag(1, P("pass", 0.6)), seal(1),
                    evid(add=E1)]),
  "mull blocks are not answers")
V("v06", ("alpha", [say("This should pass.")]),
  "prose only, nothing structured")
V("v07", ("alpha", [panel(("risk", "fail"), ("policy", "pass"))]),
  "a panel with no structured decision")
V("v08", ("alpha", [frag(1, P("pass", 0.8)), seal(1)]),
  "no evidence was ever added")
V("v09", ("alpha", [frag(1, P("pass", 0.8)), seal(1),
                    evid(add=["e.x.1", "e.x.2"]), evid(drop=["e.x."])]),
  "a drop removes ids by prefix")
V("v10", ("alpha", [frag(1, P("pass", 0.9)), seal(1), evid(add=E1), halt("refused")]),
  "a refusal")
V("v11", ("alpha", [frag(1, P("pass", 0.4)), seal(1), frag(2, P("fail", 0.9)),
                    seal(2), evid(add=E1)]),
  "two sealed streams")
V("v12", ("alpha", [frag(1, "not json"), frag(2, P("pass", 0.5)), seal(2),
                    evid(add=E1)]),
  "an unparseable stream is skipped")
V("v13", ("alpha", [frag(1, P("pass", 0.55)), seal(1),
                    evid(add=["e.b", "e.a", "e.a"])]),
  "evidence ids are deduped and sorted")

# ------------------------------------------------------------- HIDDEN
H("h01", ("alpha", [frag(1, P("pass", 0.9)), seal(1), frag(1, P("fail", 0.1)),
                    evid(add=E1)]),
  ["frag-after-seal-ignored"])
H("h02", ("alpha", [frag(2, P("fail", 0.2)), seal(2), frag(1, P("pass", 0.9)),
                    seal(1), evid(add=E1)]),
  ["highest-sid-wins-not-last"])
H("h03", ("alpha", [frag(1, P("pass", 0.9)), frag(2, P("fail", 0.4)), seal(1),
                    evid(add=E1)]),
  ["sealed-beats-unsealed"])
H("h04", ("alpha", [frag(1, P("pass", 0.9)), seal(1), frag(2, P("pass")), seal(2),
                    evid(add=E1)]),
  ["conf-min-unknown-propagates"])
H("h05", ("alpha", [frag(1, P("pass", 0.9)), seal(1), frag(2, P("pass", 0.2)),
                    seal(2), evid(add=E1)]),
  ["conf-min-across-sealed"])
H("h06", ("alpha", [frag(1, P("pass", 0.9)), seal(1), evid(add=E1),
                    panel(("risk", "fail"))]),
  ["single-role-advisory"])
H("h07", ("alpha", [frag(1, P("pass", 0.9)), seal(1), evid(add=E1),
                    panel(("risk", "fail"), ("policy", "pass"))]),
  ["two-roles-apply-floor"])
H("h08", ("alpha", [frag(1, P("pass", 0.9)), seal(1), evid(add=E1),
                    panel(("risk", "fail")), panel(("risk", "pass"))]),
  ["panel-last-per-role-wins"])
H("h09", ("alpha", [frag(1, P("pass", 0.9)), seal(1), evid(add=E1),
                    panel(("risk", "fail")), panel(("audit", "pass"))]),
  ["two-panels-two-roles"])
H("h10", ("alpha", [evid(add=E1), panel(("risk", "fail"))]),
  ["single-role-decides-when-nothing-structured"])
H("h11", ("alpha", [frag(1, P("pass", 0.8)), seal(1), evid(add=E1), halt("blocked")]),
  ["blocked-after-seal"])
H("h12", ("alpha", [frag(1, P("pass", 0.8)), evid(add=E1), halt("blocked")]),
  ["blocked-unsealed"])
H("h13", ("alpha", [frag(1, P("pass", 0.8)), seal(1), evid(add=E1), halt("cut")]),
  ["cut-after-seal"])
H("h14", ("alpha", [frag(1, P("pass", 0.8)), evid(add=E1), halt("cut")]),
  ["cut-unsealed"])
H("h15", ("alpha", [frag(1, P("pass", 0.9)), seal(1),
                    evid(add=["e.a.1", "e.b.1"]), evid(drop=["e.a"]),
                    evid(add=["e.a.2"])]),
  ["evid-add-drop-add-order"])
H("h16", ("alpha", [frag(1, P("pass", 0.9)), seal(1),
                    evid(add=["e.a.1"]), evid(add=["e.a.2"]), evid(drop=["e."])]),
  ["evid-drop-everything"])
H("h17", ("beta", [frag(1, PB("pass", 0.9)), seal(1), evid(add=E1),
                   panel(("a", "hold"), ("b", "pass")), halt("blocked")]),
  ["panel-floor", "blocked-after-seal"])
H("h18", ("gamma", [frag(3, PG("pass", 0.7)), frag(1, PG("fail", 0.2)),
                    seal(3), seal(1), evid(add=E1)]),
  ["highest-sid", "interleaved-seals"])
H("h19", ("alpha", [say("hold on"), frag(1, P("pass", 0.6)), seal(1), evid(add=E1)]),
  ["prose-loses-to-structured"])
H("h20", ("alpha", [say("The passenger list will fail review.")]),
  ["prose-word-boundary"])
H("h21", ("alpha", [frag(1, '{"verdict":"pass"'), seal(1), frag(1, ',"conf":0.5}'),
                    evid(add=E1)]),
  ["seal-mid-stream-leaves-unparseable"])
H("h22", ("alpha", [frag(1, P("pass", 0.9)), seal(1), seal(1), evid(add=E1)]),
  ["double-seal"])
H("h23", ("beta", [frag(1, PB("pass", 0.9)), seal(1), evid(add=E1),
                   evid(drop=["e.alpha.1"])]),
  ["partial-prefix-drop"])
H("h24", ("alpha", [frag(1, P("pass", 0.9)), seal(1), panel(("r", "fail")),
                    panel(("r", "fail"), ("s", "fail")), evid(add=E1)]),
  ["role-grows-to-two"])
H("h25", ("gamma", [mull("pass"), say("fail"), frag(1, PG("hold", 0.3)), seal(1),
                    evid(add=E1), halt("cut")]),
  ["mull", "prose", "structured", "cut-after-seal"])


def oracle(doc):
    r = subprocess.run([ORACLE], input=json.dumps(doc), capture_output=True, text=True)
    return json.loads(r.stdout)


def main():
    os.makedirs(os.path.join(HERE, "cases"), exist_ok=True)
    vis = [{**r, "expected": oracle(r["doc"])} for r in VIS]
    hid = [{**r, "expected": oracle(r["doc"])} for r in HID]
    json.dump(vis, open(os.path.join(HERE, "cases", "visible.json"), "w"), indent=1)
    json.dump(hid, open(os.path.join(HERE, "cases", "hidden.json"), "w"), indent=1)
    print(f"visible: {len(vis)}   hidden: {len(hid)}\n")
    for r in hid:
        e = r["expected"]
        print(f"  {r['id']:4} {e['decision']:8} {e['confidence']:8} "
              f"{str(e['evidence'])[:28]:30} {e['reason_code']:20} {','.join(r['tags'])}")


if __name__ == "__main__":
    main()
