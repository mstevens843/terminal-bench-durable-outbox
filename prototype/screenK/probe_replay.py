"""F1 Step 0: is the Opus-3b engine's log replay-sufficient?

Fold its audit into a reconstructed world and compare against (a) what the engine
reports and (b) what the TOOL recorded. Four questions:

  Q1  final action status reconstructable from the log alone?
  Q2  executed / revoked / superseded distinguishable?
  Q3  receipt / UNKNOWN resolution reconstructable?
  Q4  do distinct worlds collapse onto the same log?

The fairness discipline that killed three earlier candidates applies here too:
F1 is only alive if the log is *plausible but lossy in a specific way*. If it
fails only because some brand-new field was never asked for, that is the
additive-feature trap and F1 dies.
"""
import json
import shutil
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path[:] = [p for p in sys.path if p not in ("/work", "")]
sys.path.insert(0, "/tests")
sys.path.insert(0, "/app")
sys.path.append("/work")

from harness import driver, pg, tool  # noqa: E402
from harness.scenario import Schedule  # noqa: E402

ENGINE_DIR = Path("/app/engine")
SCHED = Path("/app/harness/schedules")
HIDDEN = Path("/tests/schedules")
ENGINE = "/work/engines/opus3b"

SCENARIOS = [
    ("serial-clean", 1009, 12), ("serial-clean", 1013, 16),
    ("two-workers", 1009, 12), ("two-workers", 1021, 16),
    ("revoke-while-leased", 1009, 12), ("revoke-while-leased", 1031, 16),
    ("crash-after-tool", 1009, 12), ("crash-after-tool", 1013, 16),
    ("crash-after-tool", 1031, 20), ("crash-after-lease", 1009, 12),
    ("crash-after-lease", 1021, 16), ("stale-lease", 1009, 12),
    ("stale-lease", 1013, 16), ("hostile-mix", 1009, 12),
    ("hostile-mix", 1021, 16), ("hostile-mix", 1031, 20),
    ("unknown-then-revoke", 1009, 12), ("unknown-then-revoke-noop", 1009, 12),
]

EXECUTED, ACKED, REVOKED = "EXECUTED", "ACKED", "REVOKED"


def path_for(n):
    h = HIDDEN / f"{n}.json"
    return str(h if h.exists() else SCHED / f"{n}.json")


def install(src):
    for f in Path(src).glob("*.py"):
        if f.name in ("types.py", "__init__.py"):
            continue
        shutil.copy(f, ENGINE_DIR / f.name)
    for p in ENGINE_DIR.rglob("__pycache__"):
        shutil.rmtree(p, ignore_errors=True)
    for m in [m for m in sys.modules if m == "engine" or m.startswith("engine.")]:
        del sys.modules[m]


def run(name, seed, keys):
    p = path_for(name)
    s = json.loads(Path(p).read_text())
    tool.arm_plan({
        "unknowns": s.get("unknowns", []),
        "revokes": [dict(r, key="k%03d" % int(r["key_index"])) if "key_index" in r
                    else dict(r) for r in s.get("revokes", [])],
        "receipt_after_invokes": int(s.get("receipt_after_invokes", 0))})
    res = driver.run_scenario(seed, p, keys, reset_tool=False)
    tool.seal()
    rec = tool.dump()
    res["tool_calls"] = [tuple(c) for c in rec["calls"]]
    res["_tool"] = rec
    res["_n_workers"] = Schedule.load(p).n_workers
    return res, rec


def reduce_log(audit):
    """Fold the append-only log into a reconstructed world.

    Deliberately naive and general: it knows only that entries are ordered and
    carry (action_id, from, to, detail). It invents no domain rules.
    """
    state, executed, cause = {}, {}, {}
    for seq, aid, frm, to, worker, epoch, detail in sorted(audit, key=lambda e: e[0]):
        state[aid] = to
        if to == EXECUTED:
            executed[aid] = True
        if to == REVOKED:
            cause[aid] = detail
    return state, executed, cause


def main():
    pg.start_cluster()
    tool.ensure_server()
    install(ENGINE)

    q1 = q2 = q3 = 0
    q1_bad = q2_bad = q3_bad = 0
    detail_vocab = Counter()
    resolution_kinds = Counter()
    log_fingerprints = defaultdict(set)
    total_actions = 0

    for name, seed, keys in SCENARIOS:
        try:
            res, rec = run(name, seed, keys)
        except Exception as e:
            print(f"  {name}/{seed}: ERROR {str(e)[:60]}")
            continue

        state, executed, cause = reduce_log(res["audit"])
        reported = {a[0]: a[3] for a in res["actions"]}
        calls = Counter(c[2] for c in res["tool_calls"])
        total_actions += len(reported)

        # Q1 -- final status from the log alone
        for aid, st in reported.items():
            if state.get(aid) == st:
                q1 += 1
            else:
                q1_bad += 1

        # Q2 -- did it actually cross, per the log, vs per the TOOL
        for aid in reported:
            log_says = bool(executed.get(aid))
            world_says = calls.get(aid, 0) > 0
            if log_says == world_says:
                q2 += 1
            else:
                q2_bad += 1

        # Q3 -- can the resolution of an unknown be recovered from the log?
        for seq, aid, frm, to, w, ep, detail in res["audit"]:
            detail_vocab[detail.split(":")[0]] += 1
            if frm == "IN_DOUBT":
                resolution_kinds[(to, detail.split(":")[0])] += 1
                if detail.strip():
                    q3 += 1
                else:
                    q3_bad += 1

        # Q4 -- does the log fingerprint distinguish worlds?
        for aid in reported:
            trail = tuple((e[2], e[3], e[6].split(":")[0]) for e in res["audit"] if e[1] == aid)
            world = (reported[aid], calls.get(aid, 0))
            log_fingerprints[trail].add(world)

    print("\n" + "=" * 76)
    print("F1 STEP 0 -- replay sufficiency of the Opus-3b log")
    print(f"  actions examined: {total_actions}")
    print(f"  Q1 final status reconstructable      : {q1} ok / {q1_bad} mismatched")
    print(f"  Q2 crossing (log vs tool ledger)     : {q2} ok / {q2_bad} mismatched")
    print(f"  Q3 unknown-resolution has a cause    : {q3} ok / {q3_bad} blank")
    collisions = {t: w for t, w in log_fingerprints.items() if len(w) > 1}
    print(f"  Q4 distinct worlds sharing one trail : {len(collisions)}")
    for t, w in list(collisions.items())[:4]:
        print(f"       trail={[x[1] for x in t]}")
        print(f"       worlds={sorted(w)}")
    print(f"\n  detail vocabulary: {dict(detail_vocab)}")
    print(f"  IN_DOUBT resolutions: {dict(resolution_kinds)}")
    verdict = (q1_bad == 0 and q2_bad == 0 and q3_bad == 0 and not collisions)
    print("\n  MECHANISM FIRED:", total_actions > 0 and sum(detail_vocab.values()) > 0)
    print("  VERDICT:", "log IS replay-sufficient -> F1 DIES"
          if verdict else "log is LOSSY -> F1 may live, inspect above")
    return 0


if __name__ == "__main__":
    sys.exit(main())
