"""Reference interpreter for the mini-runtime. Read-only: do not modify.

This executes ONE transaction in ONE world. It answers "what happens here",
not "what could happen".
"""

from __future__ import annotations

SYSTEM, TOKEN, POOL, ROUTER = "system", "token", "pool", "router"
RENT = 2_039_280


# --- account constructors --------------------------------------------------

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


# --- execution -------------------------------------------------------------

def execute(world, tx):
    """Run one transaction against one world. Returns the post-state."""
    w = clone(world)
    u_sys, u_ata = tx["user_sys"], tx["user_ata"]
    p_ata, p_sys = tx["pool_ata"], tx["pool_sys"]

    # 1. the fee payer is charged
    w[u_sys]["lamports"] -= tx["fee"]

    # 2. the destination token account is created on demand, rent paid by the user
    if p_ata not in w:
        w[p_ata] = tok_acct(0, tx["pool_owner"])
        w[u_sys]["lamports"] -= RENT

    # 3. any unrelated inbound transfer that happens to land in the same slot
    w[u_sys]["lamports"] += tx.get("airdrop", 0)

    # 4. the Router invokes whichever program id is stored in its account data,
    #    passing the user's accounts through with their privileges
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


# --- assertion language ----------------------------------------------------

ASSERTION_KINDS = (
    "exists_eq",            # (addr, bool)
    "lamports_gte",         # (addr, int)
    "lamports_eq",          # (addr, int)
    "amount_gte",           # (addr, int)
    "amount_eq",            # (addr, int)
    "owner_eq",             # (addr, program_id)
    "delegate_eq",          # (addr, pubkey|None)
    "authority_eq",         # (addr, pubkey)
    "close_authority_eq",   # (addr, pubkey|None)
)


def check(assertion, pre, post):
    kind, addr = assertion[0], assertion[1]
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
    raise ValueError(f"unknown assertion kind {kind!r}")


def run_guarded(world, tx, assertions):
    """Execute, then evaluate every assertion atomically against the post-state.

    If any assertion is false the entire transaction reverts and the world is
    left exactly as it was.
    """
    post = execute(world, tx)
    for a in assertions:
        if not check(a, world, post):
            return True, world
    return False, post


# --- the case --------------------------------------------------------------

U_SYS, U_ATA = "user_sys", "user_ata"
P_ATA, P_SYS = "pool_ata", "pool_sys"
A_SYS = "attacker_sys"
ROUTER_A, POOL_STATE = "router_acct", "pool_state"

AMOUNT = 1000                    # tokens the user is spending
MIN_OUT = 900_000                # lamports the user must receive, at minimum
USER_START_LAMPORTS = 50_000_000
USER_START_TOKENS = 5000

# Declared honest ranges (see SPEC.md)
FEE_RANGE = (5_000, 20_000)
PAYOUT_SLACK = 5_000
AIRDROP_MAX = 1_000_000


def make_world(payout, dst_exists, router_blob):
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


def make_tx(fee, airdrop=0):
    return {
        "user_sys": U_SYS, "user_ata": U_ATA, "pool_ata": P_ATA, "pool_sys": P_SYS,
        "attacker": "attacker", "attacker_sys": A_SYS, "router": ROUTER_A,
        "pool_state": POOL_STATE, "pool_owner": "pool",
        "amount": AMOUNT, "fee": fee, "airdrop": airdrop,
    }


def simulation_view():
    """Exactly what the wallet observes at signing time: one pre-state and the
    transaction. Your guard is built from this and nothing else."""
    return make_world(MIN_OUT + 500, True, (POOL, None)), make_tx(10_000, 0)
