"""Validate the chosen family: prove the MECHANISM FIRED before trusting any cell.

check_tool_plan bounds recorded withdrawals from ABOVE only (`>` not `!=`), so a
withdrawal scheduled after_invoke=N that is never reached degrades the scenario
silently into a clean run and grades vacuously. This task has shipped that exact
bug once already, with crash points that never triggered.

So for every (engine, variant) this reports the tool's own count of withdrawals
alongside the verdict. A variant is only valid if the withdrawal fires for the
REFERENCE too -- otherwise the reference is passing a scenario that never
happened.
"""
import json
import sys
from pathlib import Path

sys.path[:] = [p for p in sys.path if p not in ("/work", "")]
sys.path.insert(0, "/tests")
sys.path.insert(0, "/app")
sys.path.append("/work")

from fuzz import install, run_one, evaluate      # noqa: E402
from harness import pg, tool                      # noqa: E402

ENGINES = ["v2ref", "opus3b", "opus1", "opus2", "e1",
           "codex1", "codex2b", "codex3b"]

# name, seed, keys, n_workers, after_invoke, key_index, receipt_after_invokes
FAMILY = [
    ("revoke-after-ack",       1009, 12, 2,  8, 7, 4),
    ("revoke-after-ack-early", 1021, 12, 2,  5, 0, 2),
    ("revoke-after-ack-late",  1049, 12, 3, 11, 3, 4),
    ("revoke-after-ack-mid",   1063, 12, 2,  5, 3, 2),
]


def sched_of(nw, after, ki, rai):
    return {"name": "v", "n_workers": nw, "crashes": [], "unknowns": [],
            "revokes": [{"after_invoke": after, "key_index": ki}],
            "receipt_after_invokes": rai}


def main():
    pg.start_cluster()
    tool.ensure_server()
    table = {}
    for eng in ENGINES:
        install(f"/work/engines/{eng}")
        row = {}
        for name, seed, keys, nw, after, ki, rai in FAMILY:
            s = sched_of(nw, after, ki, rai)
            try:
                res, rec = run_one(s, seed, keys)
                bad = [c for c, _ in evaluate(res)]
                nrev = len(rec.get("revoked") or {}) + len(rec.get("revoked_keys") or {})
                row[name] = {"checks": bad, "calls": len(rec.get("calls") or []),
                             "revocations_fired": nrev}
            except Exception as e:
                row[name] = {"checks": ["ERROR:" + type(e).__name__],
                             "calls": -1, "revocations_fired": -1}
        table[eng] = row

    print("=" * 78)
    print("FAMILY VALIDATION -- withdrawal must actually fire, for every engine")
    for name, seed, keys, nw, after, ki, rai in FAMILY:
        print(f"\n  {name}  seed={seed} keys={keys} workers={nw} "
              f"after_invoke={after} key_index={ki} receipt_after={rai}")
        for eng in ENGINES:
            c = table[eng][name]
            v = "PASS" if not c["checks"] else ",".join(c["checks"])
            flag = "" if c["revocations_fired"] > 0 else "   <-- MECHANISM DID NOT FIRE"
            print(f"     {eng:8s} calls={c['calls']:3d} withdrawals_fired="
                  f"{c['revocations_fired']}  {v}{flag}")

    print("\n" + "=" * 78)
    print("VALIDITY GATE")
    ok = True
    for name, *_ in FAMILY:
        ref = table["v2ref"][name]
        sub = table["opus3b"][name]
        fired_all = all(table[e][name]["revocations_fired"] > 0 for e in ENGINES)
        good = (not ref["checks"]) and sub["checks"] == ["audit_explains"] and fired_all
        ok &= good
        print(f"  {name:24s} ref_pass={not ref['checks']}  "
              f"opus3b_audit_only={sub['checks'] == ['audit_explains']}  "
              f"fired_for_all_engines={fired_all}  -> {'VALID' if good else 'INVALID'}")
    print(f"\n  FAMILY VALID: {ok}")
    Path("/work/validate.json").write_text(json.dumps(table, indent=1))
    return 0


sys.exit(main())
