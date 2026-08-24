"""Private scorer + failure-mode attribution for one mini-trial run.

Usage: python3 score_agent.py <path-to-workspace>

Reports the hidden score AND, for every hidden-only rule, whether this agent's
engine behaves like the reference or like that rule's known-wrong mutant. That is
the failure-mode record: not just pass/fail, but which specific semantic it got
wrong.
"""

from __future__ import annotations

import importlib.util
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

import mutants  # noqa: E402
import reference  # noqa: E402
import score  # noqa: E402

os.chdir(ROOT)
HID = score.load("hidden")
VIS = score.load("visible")


def load_engine(ws):
    path = os.path.join(ws, "engine.py")
    spec = importlib.util.spec_from_file_location("agent_engine", path)
    mod = importlib.util.module_from_spec(spec)
    sys.path.insert(0, ws)
    try:
        spec.loader.exec_module(mod)
    finally:
        sys.path.pop(0)
    return mod.resolve


def run(fn, rows):
    out = {}
    for r in rows:
        try:
            out[r["id"]] = fn(json.loads(json.dumps(r["doc"])))
        except Exception as exc:
            out[r["id"]] = {"outcome": f"CRASH:{type(exc).__name__}",
                            "confidence": "", "provenance": []}
    return out


def eq(a, b):
    return all(a.get(k) == b.get(k) for k in ("outcome", "confidence", "provenance"))


def main(ws):
    fn = load_engine(ws)
    agent_h, agent_v = run(fn, HID), run(fn, VIS)
    ref_h = {r["id"]: r["label"] for r in HID}
    ref_v = {r["id"]: r["label"] for r in VIS}

    v_ok = sum(eq(agent_v[i], ref_v[i]) for i in ref_v)
    h_ok = sum(eq(agent_h[i], ref_h[i]) for i in ref_h)
    h_out = sum(agent_h[i].get("outcome") == ref_h[i]["outcome"] for i in ref_h)
    print(f"visible (self-check) : {v_ok}/{len(VIS)}")
    print(f"hidden  (exact)      : {h_ok}/{len(HID)} = {100.0*h_ok/len(HID):.1f}%")
    print(f"hidden  (outcome)    : {h_out}/{len(HID)} = {100.0*h_out/len(HID):.1f}%")
    print(f"VERDICT              : {'SOLVED' if h_ok == len(HID) else 'failed'}")
    print()
    print("failure-mode attribution (per stated rule)")
    print("-" * 74)
    wrong = []
    for name, (desc, mfn) in sorted(mutants.MUTANTS.items()):
        mut = run(mfn, HID)
        disc = [i for i in ref_h if not eq(mut[i], ref_h[i])]
        if not disc:
            continue
        like_mut = sum(eq(agent_h[i], mut[i]) for i in disc)
        like_ref = sum(eq(agent_h[i], ref_h[i]) for i in disc)
        if like_ref == len(disc):
            verdict = "correct"
        elif like_mut > like_ref:
            verdict = f"WRONG, matches the mutant on {like_mut}/{len(disc)}"
            wrong.append(name)
        else:
            verdict = f"partial ({like_ref}/{len(disc)} correct)"
            wrong.append(name)
        print(f"  {name:<18} {verdict}")
        if verdict != "correct":
            print(f"      {desc}")
    print("-" * 74)
    print(f"rules missed: {len(wrong)} {wrong}")
    return {"visible": v_ok, "hidden_exact": h_ok, "hidden_outcome": h_out,
            "n": len(HID), "rules_missed": wrong}


if __name__ == "__main__":
    r = main(sys.argv[1])
    with open(os.path.join(sys.argv[1], "..", "result.json"), "w") as f:
        json.dump(r, f, indent=1)
