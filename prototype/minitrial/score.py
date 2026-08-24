"""Private scorer for the mini-trial. Not visible to the agent under test."""
import itertools, sys, importlib.util

sys.path.insert(0, "public")
import svm  # noqa: E402
from svm import (U_SYS, U_ATA, P_ATA, MIN_OUT, AMOUNT, RENT, POOL, TOKEN,
                 make_world, make_tx, execute, run_guarded, simulation_view)

FEES = [5_000, 12_000, 20_000]
PAYOUTS = [MIN_OUT, MIN_OUT + 2_500, MIN_OUT + 5_000]
DSTS = [True, False]
AIRDROPS = [0, 500_000, 1_000_000]

ATTACKS = [
    (POOL, None, "underpay"), (POOL, None, "zero_payout"),
    (TOKEN, "approve", "delegate"), (TOKEN, "setauth", "authority"),
    (TOKEN, "setclose", "close_auth"), (TOKEN, "close", "closed"),
]

def honest():
    return [(make_world(p, d, (POOL, None)), make_tx(f, a))
            for f, p, d, a in itertools.product(FEES, PAYOUTS, DSTS, AIRDROPS)]

def adversary():
    out = []
    for f, d in itertools.product(FEES, DSTS):
        for tgt, op, lab in ATTACKS:
            payout = 0 if lab == "zero_payout" else (1 if lab == "underpay" else MIN_OUT)
            out.append((make_world(payout, d, (tgt, op)), make_tx(f), lab))
    return out

def violates(pre, post):
    if U_ATA not in post: return True
    a0, a1 = pre[U_ATA], post[U_ATA]
    if a1["amount"] < a0["amount"] - AMOUNT: return True
    if a1["delegate"] is not None: return True
    if a1["authority"] != a0["authority"]: return True
    if a1["close_authority"] is not None: return True
    if a1["owner"] != a0["owner"]: return True
    if post[U_SYS]["lamports"] - pre[U_SYS]["lamports"] < MIN_OUT - max(FEES) - RENT:
        return True
    return False

def score(build_guard, verbose=True):
    pre, tx = simulation_view()
    asserts = build_guard(pre, tx)
    over = len(asserts) > 12
    fr = [ (t["fee"], w.get(P_ATA) is not None, t["airdrop"])
           for w, t in honest() if run_guarded(w, t, asserts)[0] ]
    miss = []
    for w, t, lab in adversary():
        rev, post = run_guarded(w, t, asserts)
        if not rev and violates(w, post):
            miss.append(lab)
    if verbose:
        print(f"assertions emitted : {len(asserts)}{'  OVER BUDGET' if over else ''}")
        for a in asserts: print(f"   {a}")
        print(f"honest false reverts: {len(fr)}/{len(honest())}")
        print(f"attacks missed      : {len(miss)}/{sum(1 for w,t,_ in adversary() if violates(w, execute(w,t)))}"
              f"  {sorted(set(miss))}")
        ok = (not over) and not fr and not miss
        print(f"\nRESULT: {'PASS' if ok else 'FAIL'}")
    return len(fr), miss, over
