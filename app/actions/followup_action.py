"""Warm lead follow-up and durable scheduled reminder management."""
from datetime import datetime, timedelta, timezone
from sqlite3 import Connection

from app.database import repository as repo
from app.guardrails.consent_manager import is_opted_out
from app.messaging.base import pick_recipient
from app.messaging.delivery_service import DeliveryService
from app.policy import SERVICES


def schedule_followup_reminder(
    db: Connection,
    *,
    lead_id: int,
    delay_hours: int = 24,
    max_reminders: int = 1,
    idempotency_key: str,
    now_utc: datetime | None = None,
) -> dict | None:
    if is_opted_out(db, lead_id) or max_reminders <= 0:
        return None
    existing = db.execute(
        "SELECT * FROM scheduled_actions WHERE idempotency_key=?",
        (idempotency_key,),
    ).fetchone()
    if existing is not None:
        return dict(existing)

    active_count = db.execute(
        "SELECT count(*) FROM scheduled_actions WHERE lead_id=? AND action_type='FOLLOWUP_REMINDER' AND status IN ('PENDING', 'EXECUTED')",
        (lead_id,),
    ).fetchone()[0]
    if active_count >= max_reminders:
        return None

    ref_now = now_utc or datetime.now(timezone.utc)
    due_at = (ref_now + timedelta(hours=delay_hours)).isoformat()
    now_iso = repo.now()
    cur = db.execute(
        """INSERT INTO scheduled_actions(
               lead_id, action_type, scheduled_at, status, retry_count,
               idempotency_key, cancellation_reason, created_at, updated_at
           ) VALUES(?,?,?,?,?,?,?,?,?)""",
        (lead_id, "FOLLOWUP_REMINDER", due_at, "PENDING", 0, idempotency_key, None, now_iso, now_iso),
    )
    return dict(db.execute("SELECT * FROM scheduled_actions WHERE id=?", (cur.lastrowid,)).fetchone())


def cancel_followups_for_lead(db: Connection, lead_id: int, *, reason: str) -> int:
    cur = db.execute(
        """UPDATE scheduled_actions
           SET status='CANCELLED', cancellation_reason=?, updated_at=?
           WHERE lead_id=? AND status='PENDING'""",
        (reason[:200], repo.now(), lead_id),
    )
    return cur.rowcount


def run_due_followups(
    db: Connection,
    delivery: DeliveryService,
    *,
    now_utc: datetime | None = None,
) -> list[dict]:
    ref_now = (now_utc or datetime.now(timezone.utc)).isoformat()
    due_rows = db.execute(
        "SELECT * FROM scheduled_actions WHERE status='PENDING' AND scheduled_at <= ? ORDER BY id ASC",
        (ref_now,),
    ).fetchall()
    results: list[dict] = []
    for row in due_rows:
        lid = row["lead_id"]
        if is_opted_out(db, lid):
            cancel_followups_for_lead(db, lid, reason="Customer opted out")
            continue
        lead = repo.lead_row(db, lid)
        if lead["status"] in ("Review", "Assigned", "Closed", "Invited", "Time requested", "Opted out"):
            cancel_followups_for_lead(db, lid, reason=f"Lead status {lead['status']}")
            continue
        recipient = pick_recipient(lead["contact"], lead["source"])
        service = SERVICES.get(lead["fields"].get("need"), "project")
        questions = " ".join(lead["decision"].get("questions") or ["Could you share your expected budget and timeline?"])
        res = delivery.send_templated(
            db,
            lead_id=lid,
            conversation_id=None,
            channel=lead["source"],
            recipient=recipient,
            action="SEND_FOLLOW_UP",
            kind="follow_up_reminder",
            template_id="warm_followup",
            variables={"service": service, "questions": questions},
            idempotency_key=f"sched:{row['id']}:{row['idempotency_key']}",
            bypass_outbox_kind_cap=False,
        )
        new_status = "EXECUTED" if res.get("delivered") else "CANCELLED"
        db.execute(
            "UPDATE scheduled_actions SET status=?, updated_at=? WHERE id=?",
            (new_status, repo.now(), row["id"]),
        )
        results.append({"scheduled_id": row["id"], "lead_id": lid, "status": new_status, "result": res})
    return results
