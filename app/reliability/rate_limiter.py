"""Durable SQLite-backed communication rate-limit enforcement."""
from datetime import datetime, timedelta, timezone
from sqlite3 import Connection


def check_communication_limits(
    db: Connection,
    lead_id: int,
    *,
    kind: str,
    max_total: int = 3,
    max_followups_24h: int = 1,
    enforce_kind_uniqueness: bool = True,
    max_transactional: int | None = None,
) -> tuple[bool, str]:
    """Verify durable outbox caps and duplicate-template rules before sending."""
    existing_same = db.execute(
        "SELECT state FROM outbox WHERE lead=? AND kind=?",
        (lead_id, kind),
    ).fetchone()
    if enforce_kind_uniqueness and existing_same is not None:
        return False, "DUPLICATE_ACTION_TEMPLATE"

    total = db.execute(
        """SELECT (SELECT count(*) FROM outbox WHERE lead=? AND state != 'cancelled')
                + (SELECT count(*) FROM messages WHERE lead_id=? AND direction='outbound'
                   AND delivery_status != 'cancelled' AND idempotency_key NOT LIKE 'outbox:%')""",
        (lead_id, lead_id),
    ).fetchone()[0]
    if total >= max_total:
        return False, "RATE_LIMIT_REACHED"

    if max_transactional is not None:
        # These templates are used in response to customer booking actions.
        bookings = db.execute(
            """SELECT count(*) FROM messages WHERE lead_id=? AND direction='outbound'
               AND delivery_status != 'cancelled' AND template_id IN
               ('slot_alternatives','meeting_confirmation','meeting_reschedule','meeting_cancellation')""",
            (lead_id,),
        ).fetchone()[0]
        if bookings >= max_transactional:
            return False, "RATE_LIMIT_REACHED"

    if kind == "follow_up":
        cutoff = (datetime.now(timezone.utc) - timedelta(hours=24)).isoformat()
        recent = db.execute(
            "SELECT count(*) FROM outbox WHERE lead=? AND kind='follow_up' AND state != 'cancelled' AND created >= ?",
            (lead_id, cutoff),
        ).fetchone()[0]
        if recent >= max_followups_24h:
            return False, "FOLLOW_UP_COOLDOWN_ACTIVE"

    return True, "ALLOWED"
