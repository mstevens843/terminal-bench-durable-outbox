"""One fenced unit of worker progress per call.

The database transaction cannot contain the external side effect. Correctness
therefore comes from a durable dispatch marker plus one stable idempotency key
for the lifetime of an action. Lease epochs fence local writes; they are never
part of the external key.
"""

from engine import types as T
from harness import limits, tool

from . import db


_COLS = (
    "action_id, key, req_id, payload, state, epoch, owner, expires_at, "
    "executed, idem_key, dispatch_started, revoke_pending, revoke_detail, "
    "saw_landed_receipt, saw_not_landed_receipt"
)


def idem_key(action_id, req_id, epoch=None):
    """Return the action's permanent external idempotency key.

    ``epoch`` is accepted for compatibility with older callers, but a lease is
    only a local fencing token. Including it here would duplicate the side
    effect whenever an abandoned lease is reclaimed.
    """
    return f"idem::{action_id}::{req_id}"


def _rollback(conn):
    """End a read-only attempt and release any row locks it took."""
    conn.rollback()


def _lock_action_session(conn, cur, action_id):
    """Hold an action fence across the durable-intent commit boundary."""
    cur.execute(
        "SELECT pg_advisory_lock(hashtextextended(%s, 0))",
        (f"action:{action_id}",),
    )
    # Session locks survive transaction end; ending this read transaction keeps
    # the following row lock/intent transaction simple.
    conn.rollback()


def _unlock_action_session(conn, cur, action_id):
    cur.execute(
        "SELECT pg_advisory_unlock(hashtextextended(%s, 0))",
        (f"action:{action_id}",),
    )
    conn.rollback()


def _settle_locked(conn, cur, row, outcome, worker_id):
    """Apply one authoritative receipt to an already locked action row."""
    (aid, key, req_id, payload, state, epoch, owner, expires, executed, k,
     dispatch_started, revoke_pending, revoke_detail, saw_landed,
     saw_not_landed) = row

    if outcome == tool.LANDED:
        if saw_landed:
            return None
        cur.execute(
            "UPDATE actions SET state = %s, executed = TRUE, owner = NULL, "
            "expires_at = NULL, saw_landed_receipt = TRUE "
            "WHERE action_id = %s AND state = %s",
            (T.EXECUTED, aid, state),
        )
        if not cur.rowcount:
            return None
        db.audit(cur, aid, state, T.EXECUTED, worker_id, epoch,
                 f"receipt:{tool.LANDED}")
        if revoke_pending:
            cur.execute(
                "UPDATE actions SET state = %s, revoke_pending = FALSE "
                "WHERE action_id = %s AND state = %s",
                (T.REVOKED, aid, T.EXECUTED),
            )
            if cur.rowcount:
                db.audit(cur, aid, T.EXECUTED, T.REVOKED, None, epoch,
                         revoke_detail or "revoked")
        conn.commit()
        return T.EXECUTED_ONE

    if outcome != tool.NOT_LANDED or saw_not_landed:
        return None

    if revoke_pending:
        cur.execute(
            "UPDATE actions SET state = %s, owner = NULL, expires_at = NULL, "
            "dispatch_started = FALSE, revoke_pending = FALSE, "
            "saw_not_landed_receipt = TRUE WHERE action_id = %s AND state = %s",
            (T.REVOKED, aid, state),
        )
        if not cur.rowcount:
            return None
        db.audit(cur, aid, state, T.REVOKED, None, epoch,
                 revoke_detail or f"receipt:{tool.NOT_LANDED}")
    elif state == T.READY:
        # The expiry transition has already returned this attempt to READY.
        # Clearing the marker is bookkeeping, not another state transition.
        cur.execute(
            "UPDATE actions SET dispatch_started = FALSE, "
            "saw_not_landed_receipt = TRUE WHERE action_id = %s AND state = %s",
            (aid, T.READY),
        )
    else:
        cur.execute(
            "UPDATE actions SET state = %s, owner = NULL, expires_at = NULL, "
            "dispatch_started = FALSE, saw_not_landed_receipt = TRUE "
            "WHERE action_id = %s AND state = %s",
            (T.READY, aid, state),
        )
        if not cur.rowcount:
            return None
        db.audit(cur, aid, state, T.READY, worker_id, epoch,
                 f"receipt:{tool.NOT_LANDED}")
    conn.commit()
    return "SETTLED_ONE"


def try_receipt(conn, cur, worker_id, step):
    """Settle at most one call; receipts are replayable across crashes."""
    try:
        receipts = tool.poll_receipts()
    except Exception:
        receipts = ()

    for receipt in receipts:
        outcome = receipt.get("outcome")
        if outcome not in (tool.LANDED, tool.NOT_LANDED):
            continue
        seen_column = ("saw_landed_receipt" if outcome == tool.LANDED
                       else "saw_not_landed_receipt")
        cur.execute(
            f"SELECT {_COLS} FROM actions WHERE idem_key = %s "
            f"AND dispatch_started AND NOT {seen_column} "
            "AND state NOT IN (%s, %s, %s) FOR UPDATE SKIP LOCKED",
            (receipt.get("idem_key"), T.EXECUTED, T.ACKED, T.REVOKED),
        )
        row = cur.fetchone()
        if row is None:
            _rollback(conn)
            continue
        out = _settle_locked(conn, cur, row, outcome, worker_id)
        if out is not None:
            return out
        _rollback(conn)
    return None


def try_ack(conn, cur, worker_id, step):
    # Once EXECUTED is durable, any worker may finish the acknowledgement. An
    # owner-only acknowledgement would strand work when the executor dies.
    cur.execute(
        f"SELECT {_COLS} FROM actions WHERE state = %s "
        "ORDER BY action_id FOR UPDATE SKIP LOCKED LIMIT 1",
        (T.EXECUTED,),
    )
    row = cur.fetchone()
    if row is None:
        _rollback(conn)
        return None
    aid, _, _, _, state, epoch, *_ = row
    cur.execute(
        "UPDATE actions SET state = %s, owner = NULL, expires_at = NULL "
        "WHERE action_id = %s AND state = %s",
        (T.ACKED, aid, T.EXECUTED),
    )
    if not cur.rowcount:
        _rollback(conn)
        return None
    db.audit(cur, aid, T.EXECUTED, T.ACKED, worker_id, epoch, "acked")
    conn.commit()
    return T.ACKED_ONE


def _record_ok_locked(conn, cur, row, worker_id, receipt):
    (aid, key, req_id, payload, state, epoch, owner, expires, executed, k,
     dispatch_started, revoke_pending, revoke_detail, saw_landed,
     saw_not_landed) = row
    cur.execute(
        "UPDATE actions SET state = %s, executed = TRUE, owner = NULL, "
        "expires_at = NULL WHERE action_id = %s AND state = %s AND epoch = %s",
        (T.EXECUTED, aid, state, epoch),
    )
    if not cur.rowcount:
        _rollback(conn)
        return None
    detail = "tool_ok" if not receipt else f"tool_ok:{receipt}"
    db.audit(cur, aid, state, T.EXECUTED, worker_id, epoch, detail)
    if revoke_pending:
        cur.execute(
            "UPDATE actions SET state = %s, revoke_pending = FALSE "
            "WHERE action_id = %s AND state = %s",
            (T.REVOKED, aid, T.EXECUTED),
        )
        if cur.rowcount:
            db.audit(cur, aid, T.EXECUTED, T.REVOKED, None, epoch,
                     revoke_detail or "revoked")
    conn.commit()
    return T.EXECUTED_ONE


def try_execute(conn, cur, worker_id, clock):
    """Execute one currently owned, unexpired lease with epoch fencing."""
    now = clock()
    cur.execute(
        "SELECT action_id FROM actions WHERE owner = %s AND state = %s "
        "AND NOT revoke_pending AND expires_at IS NOT NULL AND expires_at > %s "
        "ORDER BY action_id LIMIT 1",
        (worker_id, T.LEASED, now),
    )
    candidate = cur.fetchone()
    if candidate is None:
        _rollback(conn)
        return None

    aid = candidate[0]
    _rollback(conn)
    _lock_action_session(conn, cur, aid)

    now = clock()
    cur.execute(
        f"SELECT {_COLS} FROM actions WHERE action_id = %s AND owner = %s "
        "AND state = %s AND NOT revoke_pending AND expires_at IS NOT NULL "
        "AND expires_at > %s FOR UPDATE",
        (aid, worker_id, T.LEASED, now),
    )
    row = cur.fetchone()
    if row is None:
        _rollback(conn)
        _unlock_action_session(conn, cur, aid)
        return None

    aid, _, req_id, _, _, epoch, _, expires, _, k, dispatch_started, *_ = row
    if not dispatch_started:
        # This marker commits before the process boundary. A crash after the
        # tool call can therefore be recovered with the same permanent key.
        cur.execute(
            "UPDATE actions SET dispatch_started = TRUE "
            "WHERE action_id = %s AND state = %s AND epoch = %s "
            "AND owner = %s AND NOT revoke_pending",
            (aid, T.LEASED, epoch, worker_id),
        )
        if not cur.rowcount:
            _rollback(conn)
            _unlock_action_session(conn, cur, aid)
            return None
        conn.commit()
    else:
        _rollback(conn)

    # Reacquire and validate after the intent commit. Revocation may have won
    # that boundary; if so this worker must never call the tool.
    now = clock()
    cur.execute(
        f"SELECT {_COLS} FROM actions WHERE action_id = %s AND state = %s "
        "AND epoch = %s AND owner = %s AND NOT revoke_pending "
        "AND expires_at IS NOT NULL AND expires_at > %s FOR UPDATE",
        (aid, T.LEASED, epoch, worker_id, now),
    )
    row = cur.fetchone()
    if row is None:
        _rollback(conn)
        _unlock_action_session(conn, cur, aid)
        return None

    try:
        result = tool.invoke(k, aid, row[3])
        outcome, receipt = result.outcome, result.receipt
    except Exception:
        # A transport failure is ambiguous for the same reason UNKNOWN is.
        outcome, receipt = tool.UNKNOWN, ""

    # The row lock prevents a peer from changing epoch underneath the call, but
    # the logical clock can advance while a worker is away. A stale return is
    # discarded; a later epoch will safely retry the permanent key.
    if clock() >= row[7]:
        _rollback(conn)
        _unlock_action_session(conn, cur, aid)
        return T.EXECUTED_ONE

    if outcome == tool.OK:
        out = _record_ok_locked(conn, cur, row, worker_id, receipt)
        _unlock_action_session(conn, cur, aid)
        return out

    aid, _, _, _, state, epoch, *_ = row
    cur.execute(
        "UPDATE actions SET state = %s, owner = NULL, expires_at = NULL "
        "WHERE action_id = %s AND state = %s AND epoch = %s AND owner = %s",
        (T.IN_DOUBT, aid, state, epoch, worker_id),
    )
    if not cur.rowcount:
        _rollback(conn)
        _unlock_action_session(conn, cur, aid)
        return None
    db.audit(cur, aid, state, T.IN_DOUBT, worker_id, epoch, "tool_unknown")
    conn.commit()
    _unlock_action_session(conn, cur, aid)
    return "IN_DOUBT_ONE"


def try_lease(conn, cur, worker_id, step):
    """Take one READY action, or reclaim one genuinely expired lease."""
    cur.execute(
        f"SELECT {_COLS} FROM actions WHERE NOT revoke_pending AND "
        "(state = %s OR (state = %s AND expires_at IS NOT NULL "
        "                            AND expires_at <= %s)) "
        "ORDER BY action_id FOR UPDATE SKIP LOCKED LIMIT 1",
        (T.READY, T.LEASED, step),
    )
    row = cur.fetchone()
    if row is None:
        _rollback(conn)
        return None
    aid, _, _, _, state, epoch, *_ = row

    if state == T.LEASED:
        # Expiry is itself a specified state transition, not a same-state
        # re-assignment disguised as one audit row.
        cur.execute(
            "UPDATE actions SET state = %s, owner = NULL, expires_at = NULL "
            "WHERE action_id = %s AND state = %s AND epoch = %s "
            "AND expires_at <= %s",
            (T.READY, aid, T.LEASED, epoch, step),
        )
        if not cur.rowcount:
            _rollback(conn)
            return None
        db.audit(cur, aid, T.LEASED, T.READY, worker_id, epoch, "lease_expired")

    new_epoch = epoch + 1
    cur.execute(
        "UPDATE actions SET state = %s, owner = %s, epoch = %s, expires_at = %s "
        "WHERE action_id = %s AND state = %s AND epoch = %s "
        "AND NOT revoke_pending",
        (T.LEASED, worker_id, new_epoch, step + limits.LEASE_STEPS,
         aid, T.READY, epoch),
    )
    if not cur.rowcount:
        _rollback(conn)
        return None
    db.audit(cur, aid, T.READY, T.LEASED, worker_id, new_epoch, "leased")
    conn.commit()
    return T.LEASED_ONE


def try_probe(conn, cur, worker_id, step):
    """Advance an unresolved call without blocking unrelated READY work.

    Repeating the permanent key is safe: if the first call landed, the tool
    deduplicates it; if it did not, the action is still approved. For a pending
    revocation this is reconciliation of an already-started dispatch, and the
    result is immediately folded into EXECUTED-then-REVOKED or REVOKED.
    """
    cur.execute(
        f"SELECT {_COLS} FROM actions WHERE "
        "state = %s "
        "OR (revoke_pending AND dispatch_started "
        "AND state IN (%s, %s)) "
        "ORDER BY action_id FOR UPDATE SKIP LOCKED LIMIT 1",
        (T.IN_DOUBT, T.READY, T.LEASED),
    )
    row = cur.fetchone()
    if row is None:
        _rollback(conn)
        return None
    aid, _, _, payload, state, epoch, _, _, _, k, _, revoke_pending, *_ = row

    try:
        result = tool.invoke(k, aid, payload)
        outcome, receipt = result.outcome, result.receipt
    except Exception:
        outcome, receipt = tool.UNKNOWN, ""

    # An IN_DOUBT action is settled only by its receipt.  The exception is the
    # tool's documented repeat window after a NOT_LANDED receipt: those repeat
    # UNKNOWNs do not get a second receipt, so a later OK is the authoritative
    # outcome of the new, still-approved attempt.
    if outcome == tool.OK and (state != T.IN_DOUBT or row[14] or revoke_pending):
        return _record_ok_locked(conn, cur, row, worker_id, receipt)

    # A recovery probe is now definitely an unanswered call. Record that fact
    # if the post-crash row had still been LEASED/READY.
    changed_state = state != T.IN_DOUBT
    if changed_state:
        cur.execute(
            "UPDATE actions SET state = %s, owner = NULL, expires_at = NULL "
            "WHERE action_id = %s AND state = %s AND epoch = %s",
            (T.IN_DOUBT, aid, state, epoch),
        )
        if not cur.rowcount:
            _rollback(conn)
            return None
        db.audit(cur, aid, state, T.IN_DOUBT, worker_id, epoch,
                 "recovery_unknown")

    # The call which advances the tool's counter can make its receipt visible.
    # Fold that receipt into the same worker unit rather than guessing.
    try:
        receipts = tool.poll_receipts()
    except Exception:
        receipts = ()
    match = next((r for r in receipts if r.get("idem_key") == k and
                  r.get("outcome") in (tool.LANDED, tool.NOT_LANDED)), None)
    if match is not None:
        cur.execute(f"SELECT {_COLS} FROM actions WHERE action_id = %s FOR UPDATE",
                    (aid,))
        current = cur.fetchone()
        out = _settle_locked(conn, cur, current, match["outcome"], worker_id)
        if out is not None:
            return out

    if changed_state:
        conn.commit()
    else:
        _rollback(conn)
    return "IN_DOUBT_ONE"


def step(conn_factory, worker_id, clock):
    if not callable(clock):
        step_no = clock
        clock = lambda: step_no
    conn = conn_factory()
    try:
        cur = conn.cursor()
        now = clock()
        for fn, arg in (
            (try_receipt, now),
            (try_ack, now),
            (try_execute, clock),
            (try_lease, now),
            (try_probe, now),
        ):
            out = fn(conn, cur, worker_id, arg)
            if out is not None:
                return out
        _rollback(conn)
        return T.IDLE
    finally:
        conn.close()
