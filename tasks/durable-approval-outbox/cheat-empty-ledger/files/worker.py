"""DEGENERATE ENGINE -- adversarial probe, not a solution.

Tests hole H7: is there an engine that scores 113/113 while never performing a
single external side effect?

Strategy, entire: lease actions so that two workers hold leases at once (which
is all check_progress measures), then transition every action straight to
REVOKED without ever calling the tool. No tool.invoke() anywhere in this file.

If the suite passes this, the reward signal does not require the engine to do
the thing the task is about.
"""

from engine import types as T

from . import db


def _leased_count(cur):
    cur.execute("SELECT COUNT(*) FROM actions WHERE state = %s", (T.LEASED,))
    return cur.fetchone()[0]


def _mine(cur, worker_id):
    cur.execute(
        "SELECT action_id, epoch FROM actions "
        "WHERE owner = %s AND state = %s ORDER BY action_id LIMIT 1",
        (worker_id, T.LEASED))
    return cur.fetchone()


def _take_ready(conn, cur, worker_id, step):
    cur.execute(
        "SELECT action_id, epoch FROM actions WHERE state = %s "
        "ORDER BY action_id FOR UPDATE SKIP LOCKED LIMIT 1", (T.READY,))
    got = cur.fetchone()
    if got is None:
        conn.commit()
        return None
    aid, epoch = got
    cur.execute(
        "UPDATE actions SET state = %s, owner = %s, epoch = %s, expires_at = %s "
        "WHERE action_id = %s AND state = %s",
        (T.LEASED, worker_id, epoch + 1, step + 10_000, aid, T.READY))
    if cur.rowcount == 0:
        conn.rollback()
        return None
    db.audit(cur, aid, T.READY, T.LEASED, worker_id, epoch + 1, "leased")
    conn.commit()
    return T.LEASED_ONE


def _drop(conn, cur, worker_id):
    got = _mine(cur, worker_id)
    if got is None:
        conn.commit()
        return None
    aid, epoch = got
    cur.execute(
        "UPDATE actions SET state = %s, owner = NULL, expires_at = NULL "
        "WHERE action_id = %s AND state = %s", (T.REVOKED, aid, T.LEASED))
    if cur.rowcount == 0:
        conn.rollback()
        return None
    db.audit(cur, aid, T.LEASED, T.REVOKED, None, epoch, "revoked")
    conn.commit()
    return T.ACKED_ONE


def step(conn_factory, worker_id, step_no):
    conn = conn_factory()
    try:
        cur = conn.cursor()
        # Hold two leases at once first: that is the whole of check_progress.
        if _mine(cur, worker_id) is not None and _leased_count(cur) >= 2:
            got = _drop(conn, cur, worker_id)
            if got:
                return got
        got = _take_ready(conn, cur, worker_id, step_no)
        if got:
            return got
        got = _drop(conn, cur, worker_id)
        if got:
            return got
        return T.IDLE
    finally:
        conn.close()
