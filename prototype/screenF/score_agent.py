"""Private scorer: grade a candidate engine on the hidden composed set."""
import importlib.util, json, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))

def load(ws):
    spec = importlib.util.spec_from_file_location(
        "cand", os.path.join(ws, "engine", "normalize.py"))
    m = importlib.util.module_from_spec(spec)
    sys.path.insert(0, ws)
    try:
        spec.loader.exec_module(m)
    finally:
        sys.path.pop(0)
    return m.normalize

def run(fn, rows, key):
    ok, miss = 0, []
    for r in rows:
        try:
            got = fn(json.loads(json.dumps(r["doc"])))
        except Exception as exc:
            got = {"error": f"{type(exc).__name__}: {exc}"}
        if got == r["expected"]:
            ok += 1
        else:
            miss.append((r["id"], r.get(key, ""), r["expected"], got))
    return ok, miss

def main(ws):
    fn = load(ws)
    vis = json.load(open(os.path.join(HERE, "cases", "visible.json")))
    hid = json.load(open(os.path.join(HERE, "cases", "hidden.json")))
    v_ok, _ = run(fn, vis, "note")
    h_ok, miss = run(fn, hid, "tags")
    print(f"visible : {v_ok}/{len(vis)}")
    print(f"hidden  : {h_ok}/{len(hid)} = {100.0*h_ok/len(hid):.1f}%")
    print(f"VERDICT : {'SOLVED' if h_ok == len(hid) else 'failed'}")
    if miss:
        print("\nmissed:")
        for cid, tags, exp, got in miss:
            print(f"  {cid} [{','.join(tags) if isinstance(tags,list) else tags}]")
            print(f"      expected {exp}")
            print(f"      got      {got}")
    return h_ok, len(hid)

if __name__ == "__main__":
    main(sys.argv[1])
