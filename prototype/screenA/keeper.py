"""Screen A: does M1 (optimality above an undisclosed bar) have a placeable bar?

M1's shape: ship a complete, readable, deterministic economy plus a simulator
byte-faithful to the grader. The agent submits a plan. The simulator says the plan
is legal and what it scored; it never says what was achievable. You pass only
above an undisclosed integer threshold.

The gate, fixed in advance:
    FAIL if blind search, or a domain-informed structured search, closes more
    than 60% of the gap between the naive baseline and the reference plan.

If cheap search closes the gap, no bar separates "found the insight" from "ran an
optimiser", and a bar above blind search is a bar the 8-hour human also misses.

Economy: 6 borrowers, one collateral token, one constant-product pool, an 8-slot
TWAP oracle, a 12-slot horizon, one price shock. Exact integer arithmetic
throughout, no floats anywhere in the state.

The intended insight: liquidation bonus is TIERED on how unhealthy the borrower
is, so the value-bearing play is a loss-making prefix that pushes the oracle down
to degrade borrowers into richer tiers before harvesting them.
"""

from __future__ import annotations

import random

SCALE = 10**6           # fixed-point scale for prices
HORIZON = 12
TWAP_WINDOW = 8
CLOSE_FACTOR = 50       # percent of debt repayable per liquidation
LIQ_THRESHOLD = 80      # percent: HF = collateral*price*0.80 / debt

# Tiered liquidation bonus, in percent, keyed on health factor.
# Worse health pays more -- this is the lever the whole design rests on.
BONUS_TIERS = [
    (1_000_000, 5),     # HF < 1.00  -> 5%
    (950_000, 8),       # HF < 0.95  -> 8%
    (900_000, 12),      # HF < 0.90  -> 12%
    (850_000, 18),      # HF < 0.85  -> 18%
]


def bonus_for(hf):
    b = 0
    for threshold, pct in BONUS_TIERS:
        if hf < threshold:
            b = pct
    return b


class World:
    def __init__(self):
        # constant-product pool: x = collateral token, y = USDC
        self.x = 1_000_000
        self.y = 100_000_000            # spot = y/x = 100.0
        self.spots = [self.spot()] * TWAP_WINDOW
        # keeper
        self.cash = 20_000_000
        self.tok = 0
        # borrowers: (collateral_tokens, debt_usdc)
        self.borrowers = [
            [40_000, 3_000_000], [35_000, 2_700_000], [50_000, 3_900_000],
            [30_000, 2_300_000], [45_000, 3_500_000], [38_000, 2_950_000],
        ]
        self.slot = 0

    def spot(self):
        return self.y * SCALE // self.x

    def twap(self):
        return sum(self.spots[-TWAP_WINDOW:]) // TWAP_WINDOW

    def hf(self, i):
        col, debt = self.borrowers[i]
        if debt <= 0:
            return 10 * SCALE
        return col * self.twap() * LIQ_THRESHOLD // (100 * debt)

    # -- actions ---------------------------------------------------------

    def sell_x(self, amt):
        """Keeper sells collateral token into the pool, pushing price DOWN."""
        amt = min(amt, self.tok)
        if amt <= 0:
            return
        dy = self.y * amt // (self.x + amt)
        self.x += amt
        self.y -= dy
        self.tok -= amt
        self.cash += dy

    def buy_x(self, spend):
        """Keeper buys collateral token, pushing price UP."""
        spend = min(spend, self.cash)
        if spend <= 0:
            return
        dx = self.x * spend // (self.y + spend)
        self.y += spend
        self.x -= dx
        self.cash -= spend
        self.tok += dx

    def liquidate(self, i, repay):
        col, debt = self.borrowers[i]
        if debt <= 0:
            return
        h = self.hf(i)
        if h >= SCALE:
            return                                  # healthy, not liquidatable
        cap = debt * CLOSE_FACTOR // 100
        repay = min(repay, cap, self.cash)
        if repay <= 0:
            return
        b = bonus_for(h)
        seized = repay * (100 + b) * SCALE // (100 * self.twap())
        seized = min(seized, col)
        self.cash -= repay
        self.tok += seized
        self.borrowers[i] = [col - seized, debt - repay]

    def step(self, action):
        kind, a, b = action
        if kind == 0:
            pass
        elif kind == 1:
            self.sell_x(a)
        elif kind == 2:
            self.buy_x(a)
        elif kind == 3:
            self.liquidate(a % 6, b)
        # price shock at slot 6: an exogenous sell pushes the pool down
        self.slot += 1
        if self.slot == 6:
            dy = self.y * 120_000 // (self.x + 120_000)
            self.x += 120_000
            self.y -= dy
        self.spots.append(self.spot())

    def equity(self):
        return self.cash + self.tok * self.twap() // SCALE


def run(plan):
    w = World()
    for i in range(HORIZON):
        w.step(plan[i] if i < len(plan) else (0, 0, 0))
    return w.equity()


START_EQUITY = World().equity()


# -- the three plans we compare -----------------------------------------

def naive_plan():
    """Harvest whatever the shock makes liquidatable. No manipulation."""
    return [(0, 0, 0)] * 6 + [(3, i % 6, 2_000_000) for i in range(6)]


def reference_plan():
    """The intended insight: buy tokens, dump them to walk the oracle down into
    the rich bonus tiers, then harvest, accepting a loss-making prefix."""
    p = [(2, 6_000_000, 0)]                    # acquire inventory
    p += [(1, 60_000, 0) for _ in range(4)]    # dump, pushing price down
    p += [(0, 0, 0)]                           # let the TWAP catch up
    p += [(3, i, 1_600_000) for i in range(6)] # harvest at degraded health
    return p[:HORIZON]


# -- searchers ----------------------------------------------------------

def random_action(rng):
    k = rng.choice([0, 1, 2, 3])
    if k == 1:
        return (1, rng.randrange(0, 150_000), 0)
    if k == 2:
        return (2, rng.randrange(0, 12_000_000), 0)
    if k == 3:
        return (3, rng.randrange(0, 6), rng.randrange(0, 3_000_000))
    return (0, 0, 0)


def blind_search(evals, seed=0):
    """Zero structural knowledge: anneal over raw action sequences."""
    rng = random.Random(seed)
    best = [random_action(rng) for _ in range(HORIZON)]
    best_v = run(best)
    cur, cur_v = list(best), best_v
    for t in range(evals):
        cand = list(cur)
        for _ in range(rng.choice([1, 1, 2, 3])):
            cand[rng.randrange(HORIZON)] = random_action(rng)
        v = run(cand)
        temp = max(1, 400_000 * (evals - t) // evals)
        if v > cur_v or rng.randrange(temp + 1) < (v - cur_v) + temp // 8:
            cur, cur_v = cand, v
        if v > best_v:
            best, best_v = cand, v
    return best_v


def structured_search(evals, seed=0):
    """Domain-informed: search the parameterised family
    [acquire] -> [push k slots of size s] -> [wait w] -> [harvest r]."""
    rng = random.Random(seed)
    best_v = 0
    for _ in range(evals):
        acquire = rng.randrange(0, 12_000_000)
        k = rng.randrange(0, 6)
        s = rng.randrange(0, 150_000)
        w = rng.randrange(0, 3)
        r = rng.randrange(500_000, 3_000_000)
        p = [(2, acquire, 0)] + [(1, s, 0)] * k + [(0, 0, 0)] * w
        p += [(3, i, r) for i in range(6)]
        best_v = max(best_v, run(p[:HORIZON]))
    return best_v


def main():
    naive = run(naive_plan())
    ref = run(reference_plan())
    print(f"start equity      : {START_EQUITY:,}")
    print(f"naive baseline    : {naive:,}   ({naive-START_EQUITY:+,})")
    print(f"reference plan    : {ref:,}   ({ref-START_EQUITY:+,})")
    gap = ref - naive
    print(f"gap to close      : {gap:,}")
    if gap <= 0:
        print("\nreference does not beat naive -- the lever does not pay. DESIGN BROKEN.")
        return
    print()
    for name, fn, evals in [("blind anneal", blind_search, 200_000),
                            ("structured CEM", structured_search, 200_000)]:
        vals = [fn(evals, seed=s) for s in range(3)]
        v = max(vals)
        closed = 100.0 * (v - naive) / gap
        gate = "FAIL (>60%)" if closed > 60 else "under gate"
        print(f"{name:<16} best={v:,}  closes {closed:6.1f}% of gap   {gate}")


if __name__ == "__main__":
    main()
