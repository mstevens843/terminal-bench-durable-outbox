"""One unit of worker progress per call.

Leases one ready action, executes it against the tool, then acknowledges it.
Each call does at most one of those, so workers interleave at that granularity.

Every unit is guarded by `(action_id, owner, epoch)` and every unit commits on
its own. A worker never writes under an epoch that has moved on, and never
leaves a transaction open across the tool call - the outside world is not
inside the engine's transaction and cannot be rolled back with it.
"""

from engine import types as T
from harness import limits, tool

from . import db


def try_ack(conn, cur, worker_id, step):
    """Finish an action this worker executed.

    Acknowledgement is local-only bookkeeping on an action nobody else can
    take: `try_lease` never touches EXECUTED rows, so the owner recorded at
    execution time stays the only worker that can close it out, and it does so
    under the epoch it executed under.
    """
    cur.execute(
        "SELECT action_id, epoch FROM actions WHERE owner = %s AND state = %s "
        "ORDER BY action_id FOR UPDATE SKIP LOCKED LIMIT 1",
        (worker_id, T.EXECUTED))
    got = cur.fetchone()
    if got is None:
        conn.rollback()
        return None
    action_id, epoch = got

    cur.execute(
        "UPDATE actions SET state = %s, owner = NULL, expires_at = NULL "
        "WHERE action_id = %s AND state = %s AND owner = %s AND epoch = %s",
        (T.ACKED, action_id, T.EXECUTED, worker_id, epoch))
    if cur.rowcount == 0:
        conn.rollback()
        return None
    db.audit(cur, action_id, T.EXECUTED, T.ACKED, worker_id, epoch, "acked")
    conn.commit()
    return T.ACKED_ONE


def try_execute(conn, cur, worker_id, step):
    """Run this worker's leased action against the tool.

    Only while the lease this worker holds is still good: an action whose lease
    ran out is nobody's to execute until it has been leased again at a fresh
    epoch.
    """
    cur.execute(
        "SELECT action_id, payload, epoch, idem_key, attempted FROM actions "
        "WHERE owner = %s AND state = %s AND expires_at > %s "
        "ORDER BY action_id FOR UPDATE SKIP LOCKED LIMIT 1",
        (worker_id, T.LEASED, step))
    got = cur.fetchone()
    if got is None:
        conn.rollback()
        return None
    action_id, payload, epoch, idem_key, attempted = got

    if not attempted:
        # Durable intent, committed before the side effect. A worker that dies
        # in the window below leaves this behind; without it a restart could
        # not tell that the outside world may already have moved.
        cur.execute(
            "UPDATE actions SET attempted = TRUE "
            "WHERE action_id = %s AND state = %s AND owner = %s AND epoch = %s",
            (action_id, T.LEASED, worker_id, epoch))
        if cur.rowcount == 0:
            conn.rollback()
            return None
        conn.commit()
    else:
        # A previous attempt under some epoch already recorded its intent. Drop
        # the read lock rather than hold it across the call.
        conn.rollback()

    # Same key as any earlier attempt on this action, so a repeat returns the
    # original receipt and records no second side effect.
    tool.invoke(idem_key, action_id, payload)

    cur.execute(
        "UPDATE actions SET state = %s, executed = TRUE "
        "WHERE action_id = %s AND state = %s AND owner = %s AND epoch = %s",
        (T.EXECUTED, action_id, T.LEASED, worker_id, epoch))
    if cur.rowcount == 0:
        # Revoked, or leased away, while the call was in flight. The side
        # effect stands and `attempted` records it; this worker writes no
        # transition, because none happened under its epoch.
        conn.rollback()
        return T.EXECUTED_ONE
    db.audit(cur, action_id, T.LEASED, T.EXECUTED, worker_id, epoch, "executed")
    conn.commit()
    return T.EXECUTED_ONE


def _leasable(cur, step):
    """One action to take: a lease that ran out first, else fresh work.

    Both probes are single-row index lookups, and both use SKIP LOCKED so a
    second worker takes a different action instead of queueing behind the first.
    """
    cur.execute(
        "SELECT action_id, epoch, owner FROM actions "
        "WHERE state = %s AND expires_at <= %s "
        "ORDER BY expires_at, action_id FOR UPDATE SKIP LOCKED LIMIT 1",
        (T.LEASED, step))
    got = cur.fetchone()
    if got is not None:
        return got
    cur.execute(
        "SELECT action_id, epoch, owner FROM actions WHERE state = %s "
        "ORDER BY action_id FOR UPDATE SKIP LOCKED LIMIT 1",
        (T.READY,))
    return cur.fetchone()


def try_lease(conn, cur, worker_id, step):
    """Take one READY action, or one whose lease has expired."""
    got = _leasable(cur, step)
    if got is None:
        conn.rollback()
        return None
    action_id, epoch, prev_owner = got

    if prev_owner is not None:
        # The lease ran out. That is a transition in its own right - the action
        # went back to READY when the step number passed its expiry - and the
        # log says so rather than showing one lease turning into another.
        db.audit(cur, action_id, T.LEASED, T.READY, prev_owner, epoch,
                 "lease_expired")

    epoch += 1
    cur.execute(
        "UPDATE actions SET state = %s, owner = %s, epoch = %s, expires_at = %s "
        "WHERE action_id = %s AND epoch = %s",
        (T.LEASED, worker_id, epoch, step + limits.LEASE_STEPS, action_id,
         epoch - 1))
    if cur.rowcount == 0:
        conn.rollback()
        return None
    db.audit(cur, action_id, T.READY, T.LEASED, worker_id, epoch, "leased")
    conn.commit()
    return T.LEASED_ONE


# Finish what this worker started, then take work nobody holds, and only then
# tidy up. Acknowledgement is the one unit that no other action is waiting on,
# so it goes last: a worker that acknowledged first would spend the turn its
# peer needed it to be leasing, and two workers whose three-turn cycles fall
# into step that way never hold leases at the same time even with a queue of
# READY actions in front of them.
UNITS = (try_execute, try_lease, try_ack)


def step(conn_factory, worker_id, step_no):
    conn = conn_factory()
    try:
        cur = conn.cursor()
        for fn in UNITS:
            out = fn(conn, cur, worker_id, step_no)
            if out is not None:
                return out
        conn.rollback()
        return T.IDLE
    finally:
        conn.close()
