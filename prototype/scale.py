"""Step 0, part 2: scaling and the sampling gap.

Three questions, in order of how fatal a bad answer is:

  A. Does the SOUND quotient stay enumerable (<= ~10^6, minutes in plain Python)
     while the RAW space blows past what unreduced BFS can reach in 8GB/2h?
  B. Under random scheduling, are some reachable observables rare enough that a
     sampler's discovery curve flattens well before it has actually found them
     all? That is the whole task.
  C. How rare, exactly? A sampler that finds everything in 10^5 rollouts kills
     the design; one that plateaus for 10^7 while still missing entries is what
     we want.
"""

from __future__ import annotations

import random
import sys
import time
from collections import deque

from proto import Proto


def explore_sound(proto, cap=None, report=False):
    start = proto.initial()
    seen = {proto.key_sound(start)}
    q = deque([start])
    obs = {}
    t0 = time.time()
    while q:
        s = q.popleft()
        acts = proto.enabled(s)
        if not acts:
            obs.setdefault(proto.observe(s), 0)
            obs[proto.observe(s)] += 1
            continue
        for a in acts:
            t = proto.step(s, a)
            k = proto.key_sound(t)
            if k not in seen:
                seen.add(k)
                if cap and len(seen) > cap:
                    return None, None, time.time() - t0
                q.append(t)
    return len(seen), obs, time.time() - t0


def count_raw(proto, cap):
    """Count raw states up to a cap; None means it exceeded the cap."""
    start = proto.initial()
    seen = {start}
    q = deque([start])
    while q:
        s = q.popleft()
        for a in proto.enabled(s):
            t = proto.step(s, a)
            if t not in seen:
                seen.add(t)
                if len(seen) > cap:
                    return None
                q.append(t)
    return len(seen)


def sample(proto, rollouts, seed=0):
    """Uniform-random scheduling, the default thing an agent writes."""
    rng = random.Random(seed)
    found = set()
    curve = []
    for i in range(1, rollouts + 1):
        s = proto.initial()
        for _ in range(400):
            acts = proto.enabled(s)
            if not acts:
                break
            s = proto.step(s, rng.choice(acts))
        found.add(proto.observe(s))
        if i in (10**2, 10**3, 10**4, 10**5, 10**6, 10**7):
            curve.append((i, len(found)))
    return found, curve


def main():
    print("=== A. scaling: raw vs sound ===")
    print(f"{'W':>2} {'K':>2} {'E':>2} | {'raw':>13} {'sound':>10} {'obs':>6} {'secs':>7}")
    print("-" * 60)
    grid = [(3, 3, 4), (4, 3, 5), (4, 4, 5), (5, 4, 5), (5, 4, 6), (6, 5, 6)]
    results = {}
    for (W, K, E) in grid:
        p = Proto(W, K, E)
        raw = count_raw(p, cap=3_000_000)
        snd, obs, secs = explore_sound(p, cap=3_000_000)
        results[(W, K, E)] = (raw, snd, obs)
        f = lambda x: f"{x:,}" if x is not None else ">3e6"
        print(f"{W:>2} {K:>2} {E:>2} | {f(raw):>13} {f(snd):>10} "
              f"{len(obs) if obs else 0:>6} {secs:>7.1f}")
        sys.stdout.flush()
        if snd is None:
            break

    print()
    print("=== B/C. sampling gap at the largest enumerable instance ===")
    target = None
    for key in reversed(grid):
        raw, snd, obs = results.get(key, (None, None, None))
        if snd is not None and obs:
            target = (key, snd, obs)
            break
    if not target:
        print("no enumerable instance found; adjust the grid")
        return
    (W, K, E), snd, obs = target
    p = Proto(W, K, E)
    print(f"instance W={W} K={K} E={E}: {snd:,} sound states, {len(obs)} observables")

    # rarity profile from the exhaustive run: how many terminal states produce each
    counts = sorted(obs.values())
    print(f"terminal-state multiplicity per observable: min={counts[0]} "
          f"median={counts[len(counts)//2]} max={counts[-1]}")
    singles = sum(1 for c in counts if c == 1)
    print(f"observables reachable by only ONE terminal state: {singles}/{len(obs)}")

    t0 = time.time()
    found, curve = sample(p, 200_000, seed=1)
    print(f"\nrandom-scheduler discovery curve ({time.time()-t0:.0f}s):")
    for n, c in curve:
        print(f"  {n:>9,} rollouts -> {c:>4}/{len(obs)} observables")
    missed = set(obs) - found
    print(f"  200,000 rollouts -> {len(found)}/{len(obs)}  MISSED {len(missed)}")
    if missed:
        print("\n  a missed observable (this is the trap):")
        m = sorted(missed)[0]
        print(f"    status={m[0]} log={m[1]}")


if __name__ == "__main__":
    main()
