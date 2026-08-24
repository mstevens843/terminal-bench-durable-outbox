"""Step 0 sizing prototype for `reachable-ledger-set`.

Not a task file. This exists only to answer the kill-switch questions before any
TB3 packaging work happens:

  1. Is the raw (unquotiented) reachable state space >= 10^10 at the target arity?
  2. Is the soundly-quotiented space <= ~10^6, and does it enumerate in minutes?
  3. At what arity does the NAIVE worker-symmetry quotient first disagree with the
     sound one? That break point must be beyond what unreduced BFS can reach in
     the agent's box, or the trap is disarmed.

The protocol: W interchangeable settlement workers drain K orders against an
optimistic-concurrency store, under lease-based ownership with a monotonically
increasing epoch, writing to an append-only effect log with a bounded dedup
window. Any worker may crash and restart at any step.
"""

from __future__ import annotations

import sys
from collections import deque

# ---------------------------------------------------------------------------
# Worker program counters
IDLE, LEASED, READ, DONE = 0, 1, 2, 3

# Order status
PENDING, FILLED, REFUNDED = 0, 1, 2

# Effect kinds
FILL, REFUND = 0, 1


class Proto:
    """A parameterised instance of the settlement protocol."""

    def __init__(self, workers, orders, max_epoch, dedup_window=2, fence_slack=1):
        self.W = workers
        self.K = orders
        self.MAX_EPOCH = max_epoch
        self.DEDUP = dedup_window
        # fence_slack: how stale a lease may be and still commit. This is what
        # lets a stale worker land an effect carrying an old epoch, which is the
        # only way a duplicate ever reaches the log.
        self.SLACK = fence_slack

    # -- state layout ------------------------------------------------------
    # (epoch, lease_holder, lease_epoch, status[K], version[K], log, workers)
    #   workers[w] = (pc, my_epoch, my_order, my_ver)
    #   log        = tuple of (epoch, order, kind) in emission order

    def initial(self):
        return (
            0,                              # epoch
            -1,                             # lease holder (-1 = none)
            0,                              # lease epoch
            (PENDING,) * self.K,            # status
            (0,) * self.K,                  # version
            (),                             # log
            ((IDLE, 0, -1, 0),) * self.W,   # workers
        )

    # -- enabled / step ----------------------------------------------------

    def enabled(self, s):
        """Return a list of (worker, action) pairs that may fire."""
        epoch, lh, le, status, ver, log, ws = s
        out = []
        for w in range(self.W):
            pc, me, mo, mv = ws[w]
            if pc == DONE:
                continue
            # crash is always available to a live worker that has done something
            if pc != IDLE:
                out.append((w, "crash"))
            if pc == IDLE:
                if epoch < self.MAX_EPOCH:
                    out.append((w, "acquire"))
            elif pc == LEASED:
                for k in range(self.K):
                    if status[k] == PENDING:
                        out.append((w, ("read", k)))
            elif pc == READ:
                out.append((w, "commit"))
        return out

    def step(self, s, action):
        epoch, lh, le, status, ver, log, ws = s
        w, act = action
        pc, me, mo, mv = ws[w]
        ws = list(ws)

        if act == "crash":
            ws[w] = (IDLE, 0, -1, 0)
            return (epoch, lh, le, status, ver, log, tuple(ws))

        if act == "acquire":
            epoch += 1
            lh, le = w, epoch
            ws[w] = (LEASED, epoch, -1, 0)
            return (epoch, lh, le, status, ver, log, tuple(ws))

        if isinstance(act, tuple) and act[0] == "read":
            k = act[1]
            ws[w] = (READ, me, k, ver[k])
            return (epoch, lh, le, status, ver, log, tuple(ws))

        if act == "commit":
            k = mo
            occ_ok = ver[k] == mv and status[k] == PENDING
            # Fencing is deliberately slack: a lease this many epochs stale still
            # commits. That is what admits an effect carrying an old epoch.
            fence_ok = me >= le - self.SLACK
            if occ_ok and fence_ok:
                status = list(status)
                verl = list(ver)
                status[k] = FILLED
                verl[k] += 1
                # dedup window: suppress only if an equal effect sits inside it
                dup = any(
                    e_k == k and e_kind == FILL and e_ep >= epoch - self.DEDUP
                    for (e_ep, e_k, e_kind) in log
                )
                newlog = log if dup else log + ((me, k, FILL),)
                ws[w] = (DONE, me, mo, mv)
                return (epoch, lh, le, tuple(status), tuple(verl), newlog, tuple(ws))
            # abort: back to idle, local state discarded
            ws[w] = (IDLE, 0, -1, 0)
            return (epoch, lh, le, status, ver, log, tuple(ws))

        raise ValueError(f"unknown action {act!r}")

    # -- observable --------------------------------------------------------

    def observe(self, s):
        """Terminal observable: order statuses plus the sorted effect multiset."""
        _, _, _, status, _, log, _ = s
        return (status, tuple(sorted(log)))

    def is_terminal(self, s):
        return not self.enabled(s)

    # -- quotients ---------------------------------------------------------

    def key_raw(self, s):
        return s

    def key_sound(self, s):
        """Sound quotient.

        Workers are interchangeable, so canonicalise by sorting their local
        tuples -- but the lease holder is a worker *reference*, so it must be
        canonicalised consistently with that permutation rather than kept as a
        raw id. We do that by recording, instead of the holder's id, the position
        of the holder's local tuple in the sorted order (with ties broken by a
        stable index so the mapping is well defined).
        """
        epoch, lh, le, status, ver, log, ws = s
        decorated = sorted((t, i) for i, t in enumerate(ws))
        perm = [i for (_, i) in decorated]          # sorted position -> old id
        inv = {old: new for new, old in enumerate(perm)}
        sorted_ws = tuple(t for (t, _) in decorated)
        holder = inv[lh] if lh >= 0 else -1
        return (epoch, holder, le, status, ver, tuple(sorted(log)), sorted_ws)

    def key_naive(self, s):
        """The natural-but-unsound quotient.

        Sorts the worker tuples for symmetry, and keeps the lease holder's id as
        a raw integer. That looks harmless -- the observable never mentions a
        worker id -- but the holder id is a reference into the array that was
        just permuted, so two genuinely different configurations can collide and
        two identical ones can fail to.
        """
        epoch, lh, le, status, ver, log, ws = s
        return (epoch, lh, le, status, ver, tuple(sorted(log)), tuple(sorted(ws)))


def explore(proto, keyfn, cap=None):
    """BFS the reachable state graph under a quotient; return (states, observables)."""
    start = proto.initial()
    seen = {keyfn(start)}
    q = deque([start])
    obs = set()
    while q:
        s = q.popleft()
        acts = proto.enabled(s)
        if not acts:
            obs.add(proto.observe(s))
            continue
        for a in acts:
            t = proto.step(s, a)
            k = keyfn(t)
            if k not in seen:
                seen.add(k)
                if cap and len(seen) > cap:
                    return None, None
                q.append(t)
    return len(seen), obs


def main():
    print(f"{'W':>2} {'K':>2} {'E':>2} | {'raw':>12} {'sound':>10} {'naive':>10} "
          f"| {'obs_sound':>9} {'obs_naive':>9} {'AGREE?':>7}")
    print("-" * 88)
    grid = [
        (2, 1, 2), (2, 2, 2), (2, 2, 3),
        (3, 2, 3), (3, 2, 4), (3, 3, 4),
        (4, 3, 4),
    ]
    for (W, K, E) in grid:
        p = Proto(W, K, E)
        raw, _ = explore(p, p.key_raw, cap=4_000_000)
        snd, obs_s = explore(p, p.key_sound, cap=4_000_000)
        nav, obs_n = explore(p, p.key_naive, cap=4_000_000)
        agree = "yes" if obs_s == obs_n else "NO"
        f = lambda x: f"{x:,}" if x is not None else ">cap"
        print(f"{W:>2} {K:>2} {E:>2} | {f(raw):>12} {f(snd):>10} {f(nav):>10} "
              f"| {len(obs_s) if obs_s else 0:>9} {len(obs_n) if obs_n else 0:>9} {agree:>7}")
        sys.stdout.flush()


if __name__ == "__main__":
    main()
