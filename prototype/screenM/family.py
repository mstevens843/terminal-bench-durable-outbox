"""Select the hidden variant family, with a regression floor first.

Two phases, in this order, because a result from a newly-staged engine means
nothing until that engine reproduces its KNOWN behaviour on the EXISTING graded
set. (Lesson from opus1: an incomplete copy produced 18/18 errors that looked
exactly like verifier drift.)

  phase 1  regression floor -- every engine x the 18 shipped graded scenarios
  phase 2  candidate variants -- every engine x candidate points from the 19

Prints WHICH invariant failed, never a bare pass/fail.
"""
import json
import sys
from pathlib import Path

sys.path[:] = [p for p in sys.path if p not in ("/work", "")]
sys.path.insert(0, "/tests")
sys.path.insert(0, "/app")
sys.path.append("/work")

from fuzz import install, run_one, evaluate          # noqa: E402
from harness import pg, tool                          # noqa: E402

ENGINES = ["v2ref", "opus3b", "opus1", "opus2", "e1",
           "codex1", "codex2b", "codex3b"]

# the 18 currently graded scenarios
SHIPPED = [
    ("serial-clean", 1009, 12), ("serial-clean", 1013, 16),
    ("two-workers", 1009, 12), ("two-workers", 1021, 16),
    ("revoke-while-leased", 1009, 12), ("revoke-while-leased", 1031, 16),
    ("crash-after-tool", 1009, 12), ("crash-after-tool", 1013, 16),
    ("crash-after-tool", 1031, 20),
    ("crash-after-lease", 1009, 12), ("crash-after-lease", 1021, 16),
    ("stale-lease", 1009, 12), ("stale-lease", 1013, 16),
    ("hostile-mix", 1009, 12), ("hostile-mix", 1021, 16),
    ("hostile-mix", 1031, 20),
    ("unknown-then-revoke", 1009, 12), ("unknown-then-revoke-noop", 1009, 12),
]

# candidates drawn from the 19 discriminating points, spread across
# seed x after_invoke x key_index, plus two worker-count variations.
CANDIDATES = [
    ("c-a", 1009,  8, 7, 2, 2), ("c-b", 1009,  3, 0, 2, 2),
    ("c-c", 1013,  5, 7, 2, 2), ("c-d", 1021,  5, 0, 2, 2),
    ("c-e", 1021,  8, 3, 2, 2), ("c-f", 1049, 11, 3, 2, 2),
    ("c-g", 1049,  8, 7, 2, 2), ("c-h", 1063,  5, 3, 2, 2),
    ("c-i", 1021,  8, 3, 3, 2), ("c-j", 1049, 11, 3, 3, 4),
]


def load_shipped(name):
    for d in ("/tests/schedules", "/app/harness/schedules"):
        p = Path(d) / f"{name}.json"
        if p.exists():
            return json.loads(p.read_text())
    raise FileNotFoundError(name)


def variant(after, ki, nw, rai):
    return {"name": "v", "n_workers": nw, "crashes": [], "unknowns": [],
            "revokes": [{"after_invoke": after, "key_index": ki}],
            "receipt_after_invokes": rai}


def checks(s, seed, keys):
    try:
        res, _ = run_one(s, seed, keys)
    except Exception as e:
        return ["ERROR:" + type(e).__name__]
    return [c for c, _ in evaluate(res)]


def main():
    pg.start_cluster()
    tool.ensure_server()

    print("=" * 78)
    print("PHASE 1 -- regression floor: 18 shipped graded scenarios")
    floor = {}
    for eng in ENGINES:
        install(f"/work/engines/{eng}")
        fails = []
        for name, seed, keys in SHIPPED:
            c = checks(load_shipped(name), seed, keys)
            if c:
                fails.append((name, seed, c))
        floor[eng] = fails
        n = len(SHIPPED) - len(fails)
        print(f"  {eng:8s} {n:2d}/18 scenarios clean", end="")
        print(f"   fails: {[(f[0], f[2]) for f in fails]}" if fails else "")
    Path("/work/floor.json").write_text(json.dumps(
        {k: [[a, b, c] for a, b, c in v] for k, v in floor.items()}, indent=1))

    print()
    print("=" * 78)
    print("PHASE 2 -- candidates (seed, after_invoke, key_index, workers, receipt)")
    grid = {}
    for eng in ENGINES:
        install(f"/work/engines/{eng}")
        row = {}
        for tag, seed, a, k, nw, rai in CANDIDATES:
            row[tag] = checks(variant(a, k, nw, rai), seed, 12)
        grid[eng] = row
        cells = "  ".join(
            f"{tag}:{'.' if not row[tag] else ('A' if row[tag] == ['audit_explains'] else '!' + ','.join(row[tag])[:14])}"
            for tag, *_ in CANDIDATES)
        print(f"  {eng:8s} {cells}")

    print("\n  legend  . = pass   A = audit_explains only   ! = other failure")
    print("\n  candidate detail:")
    for tag, seed, a, k, nw, rai in CANDIDATES:
        ref = grid["v2ref"][tag]
        losers = [e for e in ENGINES if e != "v2ref" and grid[e][tag]]
        mark = "USABLE " if not ref and "opus3b" in losers else "reject "
        print(f"   {mark}{tag} seed={seed} after={a:2d} key={k} nw={nw} rai={rai}"
              f"  ref={'pass' if not ref else ref}  fails={losers}")

    Path("/work/family.json").write_text(json.dumps(
        {"candidates": CANDIDATES, "grid": grid}, indent=1))
    return 0


sys.exit(main())
