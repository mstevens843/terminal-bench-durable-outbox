"""Shrink a failing schedule to the smallest that still discriminates."""
import json, sys
from pathlib import Path
sys.path[:] = [p for p in sys.path if p not in ("/work","")]
sys.path.insert(0,"/tests"); sys.path.insert(0,"/app"); sys.path.append("/work")
from fuzz import install, run_one, evaluate
from harness import pg, tool

TARGET = "audit_explains"

def checks(engine, s, seed, keys):
    install(f"/work/engines/{engine}")
    try:
        res,_ = run_one(s, seed, keys)
    except Exception as e:
        return ["ERROR:"+type(e).__name__]
    return [c for c,_ in evaluate(res)]

def discriminates(s, seed, keys):
    a = checks("opus3b", s, seed, keys)
    if TARGET not in a: return False, a, None
    b = checks("v2ref", s, seed, keys)
    return (not b), a, b

def main():
    pg.start_cluster(); tool.ensure_server()
    cands=[c for c in json.loads(Path("/work/classified.json").read_text())
           if c["class"]=="CANDIDATE" and TARGET in c["opus3b"]]
    print(f"minimizing {len(cands)} audit_explains candidate(s)\n")
    best=None
    for c in cands:
        s=dict(c["sched"]); seed=c["seed"]; keys=c["keys"]
        ok,_,_ = discriminates(s,seed,keys)
        if not ok: continue
        # greedy: drop each element while it still discriminates
        for field in ("unknowns","crashes","revokes"):
            i=0
            while i < len(s.get(field,[])):
                trial=dict(s); trial[field]=s[field][:i]+s[field][i+1:]
                ok,_,_=discriminates(trial,seed,keys)
                if ok: s=trial
                else: i+=1
        for w in (2,3,4,5):
            trial=dict(s); trial["n_workers"]=w
            ok,_,_=discriminates(trial,seed,keys)
            if ok: s=trial; break
        for k in (6,8,12,16,20):
            trial=dict(s); ok,_,_=discriminates(trial,seed,k)
            if ok: keys=k; break
        size=len(s.get("crashes",[]))+len(s.get("revokes",[]))+len(s.get("unknowns",[]))
        print(f"  minimized -> {size} events, workers={s['n_workers']} keys={keys} seed={seed}")
        print(f"    {json.dumps(s)}")
        if best is None or size<best[0]: best=(size,s,seed,keys)
    if best:
        size,s,seed,keys=best
        print(f"\n  SMALLEST DISCRIMINATING SCHEDULE ({size} events)")
        print(f"    seed={seed} keys={keys}")
        print(f"    {json.dumps(s, indent=1)}")
        a=checks("opus3b",s,seed,keys); b=checks("v2ref",s,seed,keys)
        print(f"    opus3b: {a}")
        print(f"    v2ref : {b or 'PASS'}")
        for e in ("opus1","opus2","e1"):
            print(f"    {e:7s}: {checks(e,s,seed,keys) or 'PASS'}")
        Path("/work/minimized.json").write_text(json.dumps({"sched":s,"seed":seed,"keys":keys},indent=1))
    return 0
main()
