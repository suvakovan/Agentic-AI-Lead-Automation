"""Human handover ticket creation, deduplication, and SLA escalation."""
from datetime import datetime
from sqlite3 import Connection

from app.actions.followup_action import cancel_followups_for_lead
from app.database import repository as repo
from app.policies.handover_policy import (
    build_review_summary,
    classify_priority,
    compute_due_at,
    is_overdue,
)
from app.policies.review_transitions import ACTIVE_TICKET_STATUSES
from app.services.assignment_service import SalesAssignmentService
from app.services.notification_service import notify


class HandoverService:
    def __init__(self, assignment: SalesAssignmentService | None = None) -> None:
        self.assignment = assignment or SalesAssignmentService()

    def create_or_reuse_ticket(
        self,
        db: Connection,
        *,
        lead_id: int,
        reason_code: str,
        reason_description: str,
        conversation_id: int | None = None,
        workflow_thread_id: str | None = None,
        auto_assign: bool = True,
        now_utc: datetime | None = None,
    ) -> dict:
        placeholders = ",".join("?" for _ in ACTIVE_TICKET_STATUSES)
        existing = db.execute(
            f"SELECT * FROM human_handover_tickets WHERE lead_id=? AND status IN ({placeholders}) ORDER BY id DESC LIMIT 1",
            (lead_id, *ACTIVE_TICKET_STATUSES),
        ).fetchone()
        if existing is not None:
            return {**dict(existing), "duplicate": True}

        lead = repo.lead_row(db, lead_id)
        cancel_followups_for_lead(db, lead_id, reason=f"Handover: {reason_code}")
        priority = classify_priority(reason_code)
        due_at = compute_due_at(priority, now_utc=now_utc)
        summary = build_review_summary(lead, reason_code).model_dump_json()
        now = repo.now()

        cur = db.execute(
            """INSERT INTO human_handover_tickets(
                   lead_id, conversation_id, workflow_thread_id, reason_code,
                   reason_description, priority, status, assigned_to,
                   ai_classification, ai_score, ai_confidence, suggested_action,
                   review_summary, created_at, assigned_at, accepted_at, due_at,
                   resolved_at, resolution_notes, version, updated_at
               ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (
                lead_id,
                conversation_id,
                workflow_thread_id,
                reason_code,
                reason_description[:300],
                priority,
                "PENDING",
                None,
                lead["score"],
                lead["points"],
                lead["confidence"],
                lead["decision"].get("route"),
                summary,
                now,
                None,
                None,
                due_at,
                None,
                None,
                1,
                now,
            ),
        )
        tid = cur.lastrowid
        notify(
            db,
            lead_id=lead_id,
            ticket_id=tid,
            event_type="CRITICAL_HANDOVER" if priority == "P0" else "NEW_TICKET",
            recipient="sales-review-desk",
            message=f"{priority} handover ticket #{tid} created for lead #{lead_id}: {reason_code}",
            idempotency_key=f"ticket-created:{tid}",
        )
        if auto_assign:
            self.assignment.auto_assign(
                db, ticket_id=tid, lead_id=lead_id, need=lead["fields"].get("need")
            )
        repo.audit(db, lead_id, "handover_ticket_created", ticket_id=tid, priority=priority, reason=reason_code)
        row = dict(db.execute("SELECT * FROM human_handover_tickets WHERE id=?", (tid,)).fetchone())
        row["duplicate"] = False
        return row

    def get_ticket(self, db: Connection, ticket_id: int) -> dict:
        row = db.execute("SELECT * FROM human_handover_tickets WHERE id=?", (ticket_id,)).fetchone()
        if row is None:
            raise repo.NotFound("Handover ticket not found")
        return dict(row)

    def escalate_overdue_tickets(
        self, db: Connection, *, now_utc: datetime | None = None
    ) -> list[dict]:
        placeholders = ",".join("?" for _ in ACTIVE_TICKET_STATUSES)
        rows = db.execute(
            f"SELECT * FROM human_handover_tickets WHERE status IN ({placeholders})",
            (*ACTIVE_TICKET_STATUSES,),
        ).fetchall()
        escalated: list[dict] = []
        for r in rows:
            ticket = dict(r)
            if is_overdue(ticket["due_at"], ticket["status"], now_utc=now_utc):
                note = notify(
                    db,
                    lead_id=ticket["lead_id"],
                    ticket_id=ticket["id"],
                    event_type="OVERDUE_TICKET",
                    recipient="sales-manager",
                    message=f"Ticket #{ticket['id']} ({ticket['priority']}) is overdue.",
                    idempotency_key=f"overdue:{ticket['id']}",
                )
                if note is not None:
                    escalated.append(ticket)
        return escalated
