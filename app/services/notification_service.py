"""Simulated internal application notifications with idempotent deduplication."""
from sqlite3 import Connection

from app.database import repository as repo


def notify(
    db: Connection,
    *,
    lead_id: int | None,
    ticket_id: int | None,
    event_type: str,
    recipient: str,
    message: str,
    idempotency_key: str,
) -> dict | None:
    now = repo.now()
    cur = db.execute(
        """INSERT INTO notifications(
               lead_id, ticket_id, event_type, recipient, message, status, idempotency_key, created_at
           ) VALUES(?,?,?,?,?,?,?,?)
           ON CONFLICT(idempotency_key) DO NOTHING""",
        (lead_id, ticket_id, event_type, recipient, message[:300], "SIMULATED", idempotency_key, now),
    )
    if cur.rowcount == 0:
        return None
    return dict(db.execute("SELECT * FROM notifications WHERE id=?", (cur.lastrowid,)).fetchone())
