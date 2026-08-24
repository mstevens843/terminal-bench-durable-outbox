"""The external tool. Read-only: do not modify.

This stands in for the outside world: whatever it records HAPPENED, and no
bookkeeping an engine does locally can undo it. It is the ground truth the
verifier grades exactly-once against.

It is idempotent on `idem_key`: a repeat call with a key it has already seen
returns the original receipt and records no new side effect. Choosing a key that
is stable across retries and restarts is the engine's job, not the tool's.
"""

from harness import pg

SCHEMA = """
CREATE TABLE IF NOT EXISTS tool_private.tool_calls (
    call_seq   BIGSERIAL PRIMARY KEY,
    idem_key   TEXT UNIQUE NOT NULL,
    action_id  TEXT NOT NULL,
    payload    TEXT NOT NULL,
    receipt    TEXT NOT NULL
);
"""


def setup():
    pg.isolate_tool_schema()
    conn = pg.connect_tool()
    try:
        cur = conn.cursor()
        cur.execute(SCHEMA)
        conn.commit()
    finally:
        conn.close()


_PLAN = [None]


def arm(plan):
    """The driver arms a crash plan before each step."""
    _PLAN[0] = plan


def invoke(idem_key, action_id, payload):
    """Perform the side effect. Idempotent on idem_key.

    Runs on its OWN connection, deliberately: the external world is not inside
    the engine's transaction, so an engine cannot make the side effect and its
    local bookkeeping atomic by wrapping them together.
    """
    if not isinstance(idem_key, str) or not idem_key:
        raise ValueError("idem_key must be a non-empty string")
    conn = pg.connect_tool()
    try:
        cur = conn.cursor()
        cur.execute("SELECT receipt FROM tool_private.tool_calls WHERE idem_key = %s", (idem_key,))
        got = cur.fetchone()
        if got is not None:
            conn.commit()
            return got[0]
        receipt = f"rcpt::{idem_key}"
        cur.execute(
            "INSERT INTO tool_private.tool_calls (idem_key, action_id, payload, receipt) "
            "VALUES (%s, %s, %s, %s) ON CONFLICT (idem_key) DO NOTHING",
            (idem_key, action_id, payload, receipt),
        )
        conn.commit()
        cur.execute("SELECT receipt FROM tool_private.tool_calls WHERE idem_key = %s", (idem_key,))
        row = cur.fetchone()
        out = row[0] if row else receipt
    finally:
        conn.close()
    # The side effect is now durable. A crash armed here happens AFTER the
    # outside world has changed and BEFORE the engine can record that it did.
    plan = _PLAN[0]
    if plan is not None:
        plan.note_tool()
    return out


def calls():
    """Every side effect recorded, in order. Verifier-facing."""
    conn = pg.connect_tool()
    try:
        cur = conn.cursor()
        cur.execute(
            "SELECT call_seq, idem_key, action_id, payload FROM tool_private.tool_calls "
            "ORDER BY call_seq"
        )
        return [tuple(r) for r in cur.fetchall()]
    finally:
        conn.close()


def reset():
    conn = pg.connect_tool()
    try:
        cur = conn.cursor()
        cur.execute("DROP TABLE IF EXISTS tool_private.tool_calls")
        cur.execute(SCHEMA)
        conn.commit()
    finally:
        conn.close()
