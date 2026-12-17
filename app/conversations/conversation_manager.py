"""Persistent conversation and message history management."""
from sqlite3 import Connection

from app.database import repository as repo


def get_or_create_conversation(
    db: Connection, *, lead_id: int, channel: str, initial_state: str = "OPEN"
) -> dict:
    row = db.execute(
        "SELECT * FROM conversations WHERE lead_id=? AND channel=? ORDER BY id DESC LIMIT 1",
        (lead_id, channel),
    ).fetchone()
    if row is not None:
        return dict(row)
    now = repo.now()
    cur = db.execute(
        """INSERT INTO conversations(
               lead_id, channel, state, last_customer_at, last_system_at,
               pending_response_type, active_booking_id, created_at, updated_at
           ) VALUES(?,?,?,?,?,?,?,?,?)""",
        (lead_id, channel, initial_state, now, None, None, None, now, now),
    )
    return dict(db.execute("SELECT * FROM conversations WHERE id=?", (cur.lastrowid,)).fetchone())


def update_conversation_state(
    db: Connection,
    conversation_id: int,
    *,
    state: str,
    pending_response_type: str | None = None,
    active_booking_id: int | None = None,
    customer_turn: bool = False,
    system_turn: bool = False,
) -> dict:
    now = repo.now()
    sets = ["state=?", "pending_response_type=?", "updated_at=?"]
    params: list = [state, pending_response_type, now]
    if active_booking_id is not None:
        sets.append("active_booking_id=?")
        params.append(active_booking_id)
    if customer_turn:
        sets.append("last_customer_at=?")
        params.append(now)
    if system_turn:
        sets.append("last_system_at=?")
        params.append(now)
    params.append(conversation_id)
    db.execute(f"UPDATE conversations SET {', '.join(sets)} WHERE id=?", params)
    return dict(db.execute("SELECT * FROM conversations WHERE id=?", (conversation_id,)).fetchone())
