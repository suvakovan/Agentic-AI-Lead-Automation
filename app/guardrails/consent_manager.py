"""Persistent customer consent and opt-out enforcement across restarts and identities."""
from sqlite3 import Connection

from app.database import repository as repo


def is_opted_out(db: Connection, lead_id: int) -> bool:
    """Check durable CRM opt-out state before any customer-facing action."""
    row = db.execute("SELECT opted_out, status FROM leads WHERE id=?", (lead_id,)).fetchone()
    if row is None:
        return True
    return bool(row["opted_out"]) or row["status"] == "Opted out"


def revoke_consent(
    db: Connection,
    lead_id: int,
    *,
    source: str = "customer_request",
    reason: str = "Customer opted out",
) -> dict:
    """Immediately persist opt-out, cancel unsent pending outbox items, and audit."""
    current = repo.lead_row(db, lead_id)
    facts_data = dict(current["fields"], risk="opt_out")
    decision = {
        **current["decision"],
        "route": "opt_out",
        "flag": "opt_out",
        "questions": [],
        "review_required": False,
    }
    from app.schema import Facts

    facts = Facts.model_validate(facts_data)
    repo.record(db, lead_id, facts, decision)
    repo.move(db, lead_id, "Opted out")
    db.execute(
        "UPDATE outbox SET state='cancelled' WHERE lead=? AND state='pending'",
        (lead_id,),
    )
    repo.audit(
        db,
        lead_id,
        "consent_revoked",
        source=source,
        reason=reason,
    )
    return repo.lead_row(db, lead_id)
