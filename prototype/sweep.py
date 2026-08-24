"""Step 0, part 3: find the parameter sweet spot.

Targets, all of which must hold simultaneously:
  * sound quotient  <= ~1.5e6 states and enumerable in a few minutes (the oracle
    must be comfortable, because a timeout is not a countable failure)
  * raw space       >= ~1e10, i.e. far past unreduced BFS in 8GB / 2h
  * sampling        plateaus well before finding everything

Raw is estimated rather than enumerated: the sound quotient collapses the worker
permutations, so raw ~ sound * (average orbit size), bounded above by W!. We
measure the true orbit size on a sample of reachable states instead of assuming
the bound is tight.
"""

from __future__ import annotations

import math
import random
import sys
import time
from collections import deque
from itertools import permutations

from proto import Proto


def enumerate_sound(proto, cap):
    start = proto.initial()
    seen = {proto.key_sound(start)}
    q = deque([start])
    obs = set()
    reps = []
    t0 = time.time()
    while q:
        s = q.popleft()
        if len(reps) < 400:
            reps.append(s)
        acts = proto.enabled(s)
        if not acts:
            obs.add(proto.observe(s))
            continue
        for a in acts:
            t = proto.step(s, a)
            k = proto.key_sound(t)
            if k not in seen:
                seen.add(k)
                if len(seen) > cap:
                    return None, None, None, time.time() - t0
                q.append(t)
    return len(seen), obs, reps, time.time() - t0


def mean_orbit(proto, reps):
    """Average number of distinct raw states per sound-quotient class."""
    if not reps:
        return 1.0
    tot = 0
    n = 0
    for s in reps[:200]:
        epoch, lh, le, status, ver, log, ws = s
        variants = set()
        for perm in permutations(range(proto.W)):
            new_ws = tuple(ws[perm.index(i)] for i in range(proto.W))
            new_lh = perm[lh] if lh >= 0 else -1
            variants.add((epoch, new_lh, le, status, ver, log, new_ws))
        tot += len(variants)
        n += 1
    return tot / n


def sample_curve(proto, rollouts, obs_true, seed=1):
    rng = random.Random(seed)
    found = set()
    marks = [10**3, 10**4, 10**5, 10**6, 2 * 10**6]
    curve = []
    for i in range(1, rollouts + 1):
        s = proto.initial()
        for _ in range(500):
            acts = proto.enabled(s)
            if not acts:
                break
            s = proto.step(s, rng.choice(acts))
        found.add(proto.observe(s))
        if i in marks:
            curve.append((i, len(found)))
    return found, curve


def main():
    cap = 2_500_000
    grid = [
        (6, 5, 6), (7, 5, 6), (8, 5, 6), (7, 5, 7), (8, 5, 7), (8, 6, 6),
    ]
    print(f"{'W':>2} {'K':>2} {'E':>2} | {'sound':>10} {'orbit':>7} {'raw~':>12} "
          f"{'obs':>6} {'secs':>7}")
    print("-" * 66)
    best = None
    for (W, K, E) in grid:
        p = Proto(W, K, E)
        snd, obs, reps, secs = enumerate_sound(p, cap)
        if snd is None:
            print(f"{W:>2} {K:>2} {E:>2} | {'>cap':>10} {'':>7} {'':>12} {'':>6} {secs:>7.1f}")
            continue
        orb = mean_orbit(p, reps)
        raw_est = snd * orb
        print(f"{W:>2} {K:>2} {E:>2} | {snd:>10,} {orb:>7.1f} {raw_est:>12,.0f} "
              f"{len(obs):>6} {secs:>7.1f}")
        sys.stdout.flush()
        if raw_est >= 1e9 and snd <= cap:
            best = (W, K, E, snd, obs, raw_est)

    if not best:
        print("\nno instance hit the targets; widen the grid")
        return

    W, K, E, snd, obs, raw_est = best
    print(f"\n=== sampling gap at W={W} K={K} E={E} ===")
    print(f"sound={snd:,}  raw~{raw_est:,.0f}  observables={len(obs)}")
    p = Proto(W, K, E)
    t0 = time.time()
    found, curve = sample_curve(p, 2_000_000, obs)
    for n, c in curve:
        pct = 100.0 * c / len(obs)
        print(f"  {n:>9,} rollouts -> {c:>5}/{len(obs)}  ({pct:5.1f}%)")
    missed = obs - found
    print(f"  MISSED after 2,000,000 rollouts: {len(missed)}  ({time.time()-t0:.0f}s)")
    if missed:
        print(f"  rarest-region example: {sorted(missed)[0]}")


if __name__ == "__main__":
    main()
