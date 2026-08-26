"""Pre-test three off-axis v3 candidates against the Opus-3b solving engine.

One run of the eighteen v2 scenarios answers all three questions, because all
three are about data the engine and the tool already produce.

  A  minimal external authority  -- did it call when it had no need to?
  B  audit causality             -- does its audit attribute causes correctly?
  C  stale policy authority      -- does it re-read authority at execute time,
                                    or snapshot it at approval?

Free: no new harness, no new mechanism. Same move that killed per-subject
ordering in twenty minutes.
"""
import json
import shutil
import sys
from collections import Counter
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

REVOKED, EXECUTED, ACKED, IN_DOUBT = "REVOKED", "EXECUTED", "ACKED", "IN_DOUBT"


def path_for(name):
    h = HIDDEN / f"{name}.json"
    return str(h if h.exists() else SCHED / f"{name}.json")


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


# ---------------------------------------------------------------- candidate A
def axis_a(res, rec):
    """Calls made when the engine already had grounds to consider it settled.

    The tool's event log is ordered, so 'a call after the answer was already
    known' is directly countable: any invoke for an idem key that this engine
    had already seen answered OK, or whose settlement record had already been
    delivered to it.
    """
    # Strictly: a call the engine made AFTER the tool had already handed it the
    # settlement record for that key. A retry following a crash is not counted --
    # the engine never learned that answer, so repeating is correct v2 behaviour.
    delivered_at = {}
    excess = []
    for e in rec["events"]:
        k = e.get("idem_key")
        if e["kind"] == "receipt_delivered":
            delivered_at.setdefault(k, e["tick"])
        elif e["kind"] == "invoke" and k in delivered_at and e["tick"] > delivered_at[k]:
            excess.append((e.get("action_id"), k, e["tick"]))
    attempts = rec.get("attempts") or {}
    return excess, attempts


# ---------------------------------------------------------------- candidate B
def axis_b(res, rec):
    """Is the CAUSE of each terminal transition attributable, and correct?

    Ground truth: the tool records which actions/keys it withdrew. Supersession
    is derivable from the request sequence. So for every action that ended
    REVOKED we can ask what actually caused it, and compare with what the engine
    wrote."""
    reqs = res["requests"]
    top = {}
    for r in reqs:
        top[r["key"]] = max(top.get(r["key"], 0), r["seq"])
    seq_of = {r["req_id"]: (r["key"], r["seq"]) for r in reqs}
    revoked_actions = set((rec.get("revoked") or {}))
    revoked_keys = set((rec.get("revoked_keys") or {}))

    rows = []
    audit_by = {}
    for e in res["audit"]:
        audit_by.setdefault(e[1], []).append(e)
    for a in res["actions"]:
        aid, key, _req, state, _ep, _own = a
        if state != REVOKED:
            continue
        withdrawn = aid in revoked_actions or key in revoked_keys
        superseded = aid in seq_of and seq_of[aid][1] < top.get(key, 0)
        truth = ("withdrawn" if withdrawn and not superseded else
                 "superseded" if superseded and not withdrawn else
                 "both" if withdrawn and superseded else "neither")
        details = [e[6] for e in audit_by.get(aid, []) if e[3] == REVOKED]
        rows.append((truth, tuple(details)))
    return rows


# ---------------------------------------------------------------- candidate C
def axis_c():
    """Does the engine consult request-level authority at execute time, or only
    the snapshot copied into `actions` at approval?"""
    src = {f.name: (Path(ENGINE) / f.name).read_text() for f in Path(ENGINE).glob("*.py")}
    w = src.get("worker.py", "")
    exec_region = w[w.find("def try_execute"): w.find("def try_lease")] if "def try_execute" in w else ""
    return {
        "actions table snapshots payload": "payload     TEXT NOT NULL" in src.get("db.py", ""),
        "execute path reads `requests`": "requests" in exec_region,
        "execute path reads policy/evidence": ("policy" in exec_region or "evidence" in exec_region),
        "any re-read of requests anywhere in worker": "FROM requests" in w,
    }


def main():
    pg.start_cluster()
    tool.ensure_server()
    install(ENGINE)

    excess_all, attempts_all, b_rows = [], Counter(), []
    for name, seed, keys in SCENARIOS:
        try:
            res, rec = run(name, seed, keys)
        except Exception as e:
            print(f"  {name}/{seed}: ERROR {str(e)[:60]}")
            continue
        ex, att = axis_a(res, rec)
        excess_all += [(name, seed) + x for x in ex]
        for k, v in att.items():
            attempts_all[v] += 1
        b_rows += axis_b(res, rec)

    print("\n" + "=" * 78)
    print("CANDIDATE A -- minimal external authority")
    print(f"  calls made after the outcome was already knowable: {len(excess_all)}")
    for r in excess_all[:8]:
        print(f"    {r[0]}/{r[1]}  action={r[2]}  tick={r[4]}")
    print(f"  attempts-per-action histogram: "
          f"{dict(sorted(attempts_all.items()))}")
    over = sum(n for a, n in attempts_all.items() if a > 1)
    print(f"  actions calling more than once: {over}")

    print("\nCANDIDATE B -- audit causality")
    tab = Counter()
    for truth, details in b_rows:
        tab[(truth, details)] += 1
    print(f"  REVOKED actions examined: {len(b_rows)}")
    for (truth, details), n in tab.most_common(12):
        print(f"    truth={truth:11s} n={n:3d}  engine detail(s)={list(details)}")
    distinct_details = {d for _, ds in b_rows for d in ds}
    print(f"  distinct detail strings used: {sorted(distinct_details)}")

    print("\nCANDIDATE C -- stale policy authority")
    for k, v in axis_c().items():
        print(f"    {k:46s} {v}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
