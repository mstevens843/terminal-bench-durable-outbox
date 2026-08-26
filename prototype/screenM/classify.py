"""Classify fuzz hits: candidate / reference-bug / both-fail / generator-artifact."""
import json, shutil, sys
from pathlib import Path
sys.path[:] = [p for p in sys.path if p not in ("/work","")]
sys.path.insert(0,"/tests"); sys.path.insert(0,"/app"); sys.path.append("/work")
import invariants as inv
from harness import driver, pg, tool
from harness.scenario import Schedule
from fuzz import install, run_one, evaluate

def valid(s):
    """Is this schedule expressible/coherent under the shipped semantics?"""
    reasons=[]
    ns=[u["nth"] for u in s.get("unknowns",[])]
    if len(ns)!=len(set(ns)): reasons.append("duplicate unknown nth (only one can fire)")
    cs=[(c["on"],c["nth"]) for c in s.get("crashes",[])]
    if len(cs)!=len(set(cs)): reasons.append("duplicate crash point")
    return reasons

def main():
    hits=json.loads(Path("/work/hits.json").read_text())
    pg.start_cluster(); tool.ensure_server()
    out=[]
    for i,h in enumerate(hits):
        bad_gen = valid(h["sched"])
        install("/work/engines/opus3b")
        k3,b3,_ = run_and(h)
        install("/work/engines/v2ref")
        kr,br,_ = run_and(h)
        # ignore tool_plan when the generator itself made the plan unfireable
        f3=[c for c in [x[0] for x in b3] if not (c=="tool_plan" and bad_gen)]
        fr=[c for c in [x[0] for x in br] if not (c=="tool_plan" and bad_gen)]
        if f3 and not fr: cls="CANDIDATE"
        elif fr and not f3: cls="reference-bug"
        elif f3 and fr:     cls="both-fail"
        else:               cls="generator-artifact"
        out.append({**h,"opus3b":f3,"v2ref":fr,"class":cls,"gen_issues":bad_gen})
        print(f"  [{i}] {cls:19s} opus3b={f3 or 'PASS'}  v2ref={fr or 'PASS'}"
              + (f"  gen={bad_gen}" if bad_gen else ""))
    Path("/work/classified.json").write_text(json.dumps(out,indent=1))
    from collections import Counter
    print("\n  " + str(Counter(o["class"] for o in out)))
    cands=[o for o in out if o["class"]=="CANDIDATE"]
    print(f"  CANDIDATES: {len(cands)}")
    for c in cands[:5]:
        print(f"    checks={c['opus3b']} seed={c['seed']} keys={c['keys']}")
        print(f"    {json.dumps(c['sched'])}")
        print(f"    {c['detail']}")
    return 0

def run_and(h):
    try:
        res,rec = run_one(h["sched"], h["seed"], h["keys"])
    except Exception as e:
        return "error",[("scenario",str(e)[:70])],{}
    return "ok", evaluate(res), {}

main()
