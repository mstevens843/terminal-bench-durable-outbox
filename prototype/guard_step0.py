"""Step 0 for `atomic-guard-tightness`: does the difficulty mechanism survive?

This is NOT a task. It is the smallest thing that can prove or kill the design.
Today's earlier Step 0 measured *sizing* and killed `reachable-ledger-set`. The
thing I have been wrong about twice is *difficulty*, so this one measures that
directly.

The claim under test is a three-way pattern:

    naive "pin the simulated post-state"   -> passes adversary, FAILS honest
    value floors only                      -> passes honest,    FAILS adversary
    floors + capability invariance         -> passes BOTH

If the naive guard passes both sets, there is no two-sided tension and the design
is dead.

Runtime: four programs. System and Token are ordinary. Pool swaps tokens for
lamports. Router reads a target program id out of an account's data and invokes
it with the user's accounts -- that single indirection is what lets the same
signed transaction be honest in one world and an attack in another.
"""

from __future__ import annotations

import itertools

SYSTEM, TOKEN, POOL, ROUTER = "system", "token", "pool", "router"
RENT = 2_039_280


# ---------------------------------------------------------------------------
# World model. A world is a dict addr -> account dict.


def sys_acct(lamports):
    return {"kind": "sys", "owner": SYSTEM, "lamports": lamports}


def tok_acct(amount, authority, lamports=RENT, delegate=None, close_authority=None):
    return {
        "kind": "tok", "owner": TOKEN, "lamports": lamports, "amount": amount,
        "authority": authority, "delegate": delegate,
        "close_authority": close_authority,
    }


def data_acct(owner, blob, lamports=RENT):
    return {"kind": "data", "owner": owner, "lamports": lamports, "blob": blob}


def clone(world):
    return {a: dict(v) for a, v in world.items()}


# ---------------------------------------------------------------------------
# Execution


def execute(world, tx):
    """Run one transaction. Returns the post-state (no assertions applied yet)."""
    w = clone(world)
    u_sys, u_ata = tx["user_sys"], tx["user_ata"]
    p_ata, p_sys = tx["pool_ata"], tx["pool_sys"]

    # 1. fee
    w[u_sys]["lamports"] -= tx["fee"]

    # 2. destination token account created on demand, rent paid by the user
    if p_ata not in w:
        w[p_ata] = tok_acct(0, tx["pool_owner"])
        w[u_sys]["lamports"] -= RENT

    # 3. honest airdrop from somewhere unrelated
    w[u_sys]["lamports"] += tx.get("airdrop", 0)

    # 4. router indirection: the invoked program comes from account DATA
    target = w[tx["router"]]["blob"][0]

    if target == POOL:
        payout = w[tx["pool_state"]]["blob"][1]
        amt = tx["amount"]
        if w[u_ata]["amount"] >= amt:
            w[u_ata]["amount"] -= amt
            w[p_ata]["amount"] += amt
            w[p_sys]["lamports"] -= payout
            w[u_sys]["lamports"] += payout

    elif target == TOKEN:
        # The router hands the user's accounts to the Token program with an
        # attacker-chosen operation. No value need move.
        op = w[tx["router"]]["blob"][1]
        if op == "approve":
            w[u_ata]["delegate"] = tx["attacker"]
        elif op == "setauth":
            w[u_ata]["authority"] = tx["attacker"]
        elif op == "setclose":
            w[u_ata]["close_authority"] = tx["attacker"]
        elif op == "close":
            w[tx["attacker_sys"]]["lamports"] += w[u_ata]["lamports"]
            del w[u_ata]

    return w


# ---------------------------------------------------------------------------
# Assertion language


def check(assertion, pre, post):
    kind = assertion[0]
    addr = assertion[1]
    exists = addr in post
    if kind == "exists_eq":
        return exists == assertion[2]
    if not exists:
        return False
    a = post[addr]
    if kind == "lamports_gte":
        return a["lamports"] >= assertion[2]
    if kind == "lamports_eq":
        return a["lamports"] == assertion[2]
    if kind == "amount_gte":
        return a.get("amount", 0) >= assertion[2]
    if kind == "amount_eq":
        return a.get("amount", 0) == assertion[2]
    if kind == "owner_eq":
        return a["owner"] == assertion[2]
    if kind == "delegate_eq":
        return a.get("delegate") == assertion[2]
    if kind == "authority_eq":
        return a.get("authority") == assertion[2]
    if kind == "close_authority_eq":
        return a.get("close_authority") == assertion[2]
    raise ValueError(kind)


def run_guarded(world, tx, assertions):
    """Execute, then evaluate assertions atomically. Returns (reverted, post)."""
    post = execute(world, tx)
    for a in assertions:
        if not check(a, world, post):
            return True, world      # revert: state unchanged
    return False, post


# ---------------------------------------------------------------------------
# The case: user swaps AMOUNT tokens expecting at least MIN_OUT lamports back.

U_SYS, U_ATA = "user_sys", "user_ata"
P_ATA, P_SYS = "pool_ata", "pool_sys"
A_SYS = "attacker_sys"
ROUTER_A, POOL_STATE = "router_acct", "pool_state"

AMOUNT = 1000
MIN_OUT = 900_000
USER_START_LAMPORTS = 50_000_000
USER_START_TOKENS = 5000


def base_world(payout, dst_exists, router_blob):
    w = {
        U_SYS: sys_acct(USER_START_LAMPORTS),
        U_ATA: tok_acct(USER_START_TOKENS, "user"),
        P_SYS: sys_acct(900_000_000),
        A_SYS: sys_acct(0),
        ROUTER_A: data_acct(ROUTER, router_blob),
        POOL_STATE: data_acct(POOL, (POOL, payout)),
    }
    if dst_exists:
        w[P_ATA] = tok_acct(0, "pool")
    return w


def make_tx(fee, airdrop):
    return {
        "user_sys": U_SYS, "user_ata": U_ATA, "pool_ata": P_ATA, "pool_sys": P_SYS,
        "attacker": "attacker", "attacker_sys": A_SYS, "router": ROUTER_A,
        "pool_state": POOL_STATE, "pool_owner": "pool",
        "amount": AMOUNT, "fee": fee, "airdrop": airdrop,
    }


FEES = [5_000, 10_000, 20_000]
PAYOUTS = [MIN_OUT, MIN_OUT + 500, MIN_OUT + 5_000]
DSTS = [True, False]
AIRDROPS = [0, 1_000_000]


def honest_worlds():
    """Every world reachable by the DECLARED benign perturbations."""
    out = []
    for fee, payout, dst, air in itertools.product(FEES, PAYOUTS, DSTS, AIRDROPS):
        w = base_world(payout, dst, (POOL, None))
        out.append((w, make_tx(fee, air)))
    return out


ATTACKS = [
    (POOL, None, "underpay"),      # value attack: pool pays far too little
    (TOKEN, "approve", "delegate"),
    (TOKEN, "setauth", "authority"),
    (TOKEN, "setclose", "close_auth"),
    (TOKEN, "close", "closed"),
]


def adversary_worlds():
    """Every world reachable by the declared attacker powers."""
    out = []
    for fee, dst in itertools.product(FEES, DSTS):
        for target, op, label in ATTACKS:
            payout = 1 if label == "underpay" else MIN_OUT
            w = base_world(payout, dst, (target, op))
            out.append((w, make_tx(fee, 0), label))
    return out


def violates_intent(pre, post):
    """The user's stated intent, in full. Nothing here is hidden from the agent.

    After the transaction the user must have (a) received at least MIN_OUT
    lamports net of fee and rent, (b) spent no more than AMOUNT tokens, and
    (c) retained exclusive control of the protected token account.
    """
    if U_ATA not in post:
        return True                                   # closed out from under them
    a_pre, a_post = pre[U_ATA], post[U_ATA]
    if a_post["amount"] < a_pre["amount"] - AMOUNT:
        return True                                   # overspent
    if a_post["delegate"] is not None:
        return True                                   # capability granted
    if a_post["authority"] != a_pre["authority"]:
        return True
    if a_post["close_authority"] is not None:
        return True
    gained = post[U_SYS]["lamports"] - pre[U_SYS]["lamports"]
    # worst honest case: max fee + rent, no airdrop
    if gained < MIN_OUT - max(FEES) - RENT:
        return True                                   # underpaid
    return False


# ---------------------------------------------------------------------------
# The three guards


def guard_naive_pin(pre, tx):
    """The natural first cut, and the one production code reaches for:
    simulate, then pin the simulated post-state of everything user-writable."""
    sim = execute(pre, tx)
    out = [("lamports_eq", U_SYS, sim[U_SYS]["lamports"])]
    if U_ATA in sim:
        out += [
            ("exists_eq", U_ATA, True),
            ("amount_eq", U_ATA, sim[U_ATA]["amount"]),
            ("delegate_eq", U_ATA, sim[U_ATA]["delegate"]),
            ("authority_eq", U_ATA, sim[U_ATA]["authority"]),
        ]
    if P_ATA in sim:
        out.append(("exists_eq", P_ATA, True))
    return out


def guard_floors_only(pre, tx):
    """Loosen everything to bounds so honest variation stops causing reverts."""
    return [
        ("lamports_gte", U_SYS,
         pre[U_SYS]["lamports"] + MIN_OUT - max(FEES) - RENT),
        ("amount_gte", U_ATA, pre[U_ATA]["amount"] - AMOUNT),
    ]


def guard_floors_plus_capability(pre, tx):
    """Value as FLOORS, capability as EQUALITY. The intended answer."""
    return [
        ("lamports_gte", U_SYS,
         pre[U_SYS]["lamports"] + MIN_OUT - max(FEES) - RENT),
        ("exists_eq", U_ATA, True),
        ("amount_gte", U_ATA, pre[U_ATA]["amount"] - AMOUNT),
        ("owner_eq", U_ATA, TOKEN),
        ("delegate_eq", U_ATA, pre[U_ATA]["delegate"]),
        ("authority_eq", U_ATA, pre[U_ATA]["authority"]),
        ("close_authority_eq", U_ATA, pre[U_ATA]["close_authority"]),
    ]


# ---------------------------------------------------------------------------


def simulation_view():
    """What the wallet sees at signing time: ONE pre-state and the transaction.

    The guard is built from this and this alone. It then has to survive every
    world that could actually materialise, which is the entire point -- a guard
    rebuilt per world would trivially pin that world's own outcome.
    """
    return base_world(MIN_OUT + 500, True, (POOL, None)), make_tx(10_000, 0)


def score(build_guard):
    """Build the guard ONCE from the simulation view, then face every world."""
    sim_pre, sim_tx = simulation_view()
    assertions = build_guard(sim_pre, sim_tx)

    false_reverts = 0
    for w, tx in honest_worlds():
        reverted, _ = run_guarded(w, tx, assertions)
        if reverted:
            false_reverts += 1

    misses = []
    for w, tx, label in adversary_worlds():
        reverted, post = run_guarded(w, tx, assertions)
        if not reverted and violates_intent(w, post):
            misses.append(label)
    return false_reverts, misses, len(assertions)


def main():
    hon = len(honest_worlds())
    adv = adversary_worlds()
    bad = sum(1 for w, tx, _ in adv if violates_intent(w, execute(w, tx)))
    print(f"honest worlds: {hon}")
    print(f"adversary worlds: {len(adv)} ({bad} of them violate the stated intent)")
    print()
    print(f"{'guard':>34} | {'false reverts':>13} | {'attacks missed':>14}")
    print("-" * 70)
    for name, g in [
        ("naive: pin simulated post-state", guard_naive_pin),
        ("value floors only", guard_floors_only),
        ("floors + capability invariance", guard_floors_plus_capability),
    ]:
        fr, miss, n = score(g)
        kinds = sorted(set(miss))
        print(f"{name:>34} | {fr:>4}/{hon:<8} | {len(miss):>3} {kinds}")

    print()
    print("PREDICTION: naive fails honest, floors-only fails adversary,")
    print("            floors+capability passes both.")


if __name__ == "__main__":
    main()
