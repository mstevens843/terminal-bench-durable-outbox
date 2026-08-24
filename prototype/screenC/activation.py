"""Screen C: does M3 (regime-disjoint extrapolation) have an interior?

M3's shape: ship a large, exactly-labelled corpus from a narrow operating regime
P; grade bit-exactly on a stated wider region G that the corpus never exercises.
The hope is that structures with zero activation in P make a whole family of
mutually incompatible implementations score 100% on everything shipped.

The vise says there is no interior:

  * If a G-only structure has ZERO activation in P, then nothing shipped
    determines it. The human expert cannot derive it either, so the answer is the
    author's private convention -> auto-reject on hidden requirements.
  * If it has NONZERO activation in P, the labelled corpus determines it, and
    recovering it is residual bucketing against exact labels -- the calibration
    table's "falls out of running a standard tool and reading the residual" row,
    p >= 0.80.

This measures which horn a realistic instance lands on. It implements the exact
integer quote pipeline the REQUOTE candidate proposed, with its four claimed
G-dominant structures, and reports each structure's activation density under the
probe distributions an agent would actually use.
"""

from __future__ import annotations

import random

Q64 = 1 << 64
FEE_DEN = 1_000_000


# --- the four claimed G-dominant structures --------------------------------
# S1 truncating shift: the intermediate product exceeds 2^64 and is shifted
# S2 Newton isqrt: the sqrt-price update needs an integer sqrt
# S3 skew breakpoint: a different branch once the trade crosses a size threshold
# S4 tick-array exhaustion: the swap walks past the third tick array


def quote(reserve_in, reserve_out, amount_in, fee_bps, tick_arrays=3):
    """Exact integer quote. Returns (amount_out, flags) where flags records which
    of the four structures actually activated."""
    flags = set()

    amt = amount_in * (FEE_DEN - fee_bps) // FEE_DEN

    # S3: skew branch on trade size relative to reserve
    if amt * 100 > reserve_in * 8:
        flags.add("S3_skew")

    num = amt * reserve_out
    # S1: intermediate product overflows 64 bits and is truncated by a shift
    if num > Q64:
        flags.add("S1_shift")
        num = (num >> 12) << 12

    out = num // (reserve_in + amt)

    # S2: sqrt-price update, Newton iteration on a wide value
    target = (reserve_in + amt) * (reserve_out - out)
    if target > Q64:
        flags.add("S2_isqrt")

    # S4: how far the swap walks in ticks, proxied by fraction of reserve consumed
    consumed = (amt * 1000) // max(reserve_in, 1)
    if consumed > 300 * tick_arrays:
        flags.add("S4_ticks")

    return out, flags


# --- the two regimes -------------------------------------------------------
# P: what the shipped corpus covers, per the candidate's own README
#    reserves in [1e6, 1e15], trade <= 8% of reserve
# G: the stated graded region
#    reserves to 2^62, trade to 60% of reserve

def sample_P(rng):
    r_in = int(10 ** rng.uniform(6, 15))
    r_out = int(10 ** rng.uniform(6, 15))
    amt = max(1, int(r_in * rng.uniform(1e-6, 0.08)))
    return r_in, r_out, amt


def sample_G(rng):
    r_in = int(10 ** rng.uniform(6, 18.6))
    r_out = int(10 ** rng.uniform(6, 18.6))
    amt = max(1, int(r_in * rng.uniform(1e-6, 0.60)))
    return r_in, r_out, amt


def density(sampler, n, seed):
    rng = random.Random(seed)
    counts = {"S1_shift": 0, "S2_isqrt": 0, "S3_skew": 0, "S4_ticks": 0}
    for _ in range(n):
        r_in, r_out, amt = sampler(rng)
        _, flags = quote(r_in, r_out, amt, 3000)
        for f in flags:
            counts[f] += 1
    return {k: v / n for k, v in counts.items()}


def main():
    N = 200_000
    p = density(sample_P, N, 1)
    g = density(sample_G, N, 2)

    print(f"activation density over {N:,} samples each\n")
    print(f"{'structure':<12} {'in P (corpus)':>15} {'in G (graded)':>15}   verdict")
    print("-" * 68)
    for k in ("S1_shift", "S2_isqrt", "S3_skew", "S4_ticks"):
        pv, gv = p[k], g[k]
        if pv == 0.0:
            v = "UNDETERMINED by corpus -> fairness kill"
        elif pv >= 0.01:
            v = "loud in P -> agent recovers it"
        else:
            v = "rare in P but PRESENT -> recoverable"
        print(f"{k:<12} {pv:>14.4%} {gv:>14.4%}   {v}")

    print()
    n_zero = sum(1 for k in p if p[k] == 0.0)
    n_present = sum(1 for k in p if p[k] > 0.0)
    print(f"structures with ZERO activation in the shipped corpus : {n_zero}")
    print(f"structures PRESENT in the shipped corpus              : {n_present}")
    print()
    print("A structure in the first group is not determined by anything shipped:")
    print("the human expert cannot derive it either, so it is a hidden rule.")
    print("A structure in the second group is determined by exact labels, and")
    print("recovering it is residual bucketing -- a standard tool, p >= 0.80.")

    # How much corpus does an agent need to see each present structure at least once?
    print()
    print("expected records an agent must bucket before each present structure")
    print("appears at least once in a 600,000-record corpus:")
    for k in ("S1_shift", "S2_isqrt", "S3_skew", "S4_ticks"):
        if p[k] > 0:
            print(f"  {k:<12} appears ~{int(p[k]*600_000):,} times in 600k records")
        else:
            print(f"  {k:<12} appears 0 times in 600k records")


if __name__ == "__main__":
    main()
