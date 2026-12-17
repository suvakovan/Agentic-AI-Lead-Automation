"""Human review decision processing, corrections, takeover, and safe resumption."""
import json
from sqlite3 import Connection

from app.actions.followup_action import cancel_followups_for_lead
from app.database import repository as repo
from app.guardrails.consent_manager import is_opted_out
from app.policies.review_transitions import validate_review_transition
from app.schema import Facts
from app.schemas.handover import ReviewDecisionRequest
from app.schemas.scoring import ScoreInput
from app.scoring.engine import evaluate
from app.scoring.history import save as save_score
from app.services.notification_service import notify


class ReviewService:
    def accept_ticket(
        self, db: Connection, *, ticket_id: int, reviewer_id: str, expected_version: int
    ) -> dict:
        row = db.execute("SELECT * FROM human_handover_tickets WHERE id=?", (ticket_id,)).fetchone()
        if row is None:
            raise repo.NotFound("Handover ticket not found")
        target = validate_review_transition(row["status"], "ACCEPTED")
        now = repo.now()
        cur = db.execute(
            """UPDATE human_handover_tickets
               SET status=?, accepted_at=coalesce(accepted_at, ?), version=version+1, updated_at=?
               WHERE id=? AND version=?""",
            (target, now, now, ticket_id, expected_version),
        )
        if cur.rowcount == 0:
            raise repo.Conflict("Stale ticket version.")
        repo.audit(db, row["lead_id"], "ticket_accepted", ticket_id=ticket_id, reviewer=reviewer_id)
        return dict(db.execute("SELECT * FROM human_handover_tickets WHERE id=?", (ticket_id,)).fetchone())

    def takeover_ticket(
        self, db: Connection, *, ticket_id: int, reviewer_id: str, expected_version: int, note: str
    ) -> dict:
        row = db.execute("SELECT * FROM human_handover_tickets WHERE id=?", (ticket_id,)).fetchone()
        if row is None:
            raise repo.NotFound("Handover ticket not found")
        target = validate_review_transition(row["status"], "MANUAL_TAKEOVER")
        cancel_followups_for_lead(db, row["lead_id"], reason="Manual takeover")
        now = repo.now()
        cur = db.execute(
            """UPDATE human_handover_tickets
               SET status=?, resolution_notes=?, version=version+1, updated_at=?
               WHERE id=? AND version=?""",
            (target, note or "Manual human takeover", now, ticket_id, expected_version),
        )
        if cur.rowcount == 0:
            raise repo.Conflict("Stale ticket version.")
        repo.move(db, row["lead_id"], "Assigned")
        repo.audit(db, row["lead_id"], "manual_takeover", ticket_id=ticket_id, reviewer=reviewer_id)
        return dict(db.execute("SELECT * FROM human_handover_tickets WHERE id=?", (ticket_id,)).fetchone())

    def submit_decision(
        self,
        db: Connection,
        *,
        ticket_id: int,
        reviewer_id: str,
        req: ReviewDecisionRequest,
    ) -> dict:
        existing_dec = db.execute(
            "SELECT * FROM human_review_decisions WHERE idempotency_key=?", (req.idempotency_key,)
        ).fetchone()
        if existing_dec is not None:
            ticket = dict(db.execute("SELECT * FROM human_handover_tickets WHERE id=?", (ticket_id,)).fetchone())
            return {"ticket": ticket, "decision": dict(existing_dec), "duplicate": True}

        row = db.execute("SELECT * FROM human_handover_tickets WHERE id=?", (ticket_id,)).fetchone()
        if row is None:
            raise repo.NotFound("Handover ticket not found")
        lead = repo.lead_row(db, row["lead_id"])
        lid = row["lead_id"]

        # Opt-out always overrides human approval for outbound automation
        if req.decision_type in ("APPROVE", "EDIT_AND_APPROVE", "RESUME_AUTOMATION") and is_opted_out(db, lid):
            raise repo.Conflict("Customer has opted out; automated actions remain blocked.")

        prev_values = {
            "score": lead["score"],
            "points": lead["points"],
            "fields": lead["fields"],
            "status": row["status"],
        }
        corrected = dict(req.corrected_fields or {})
        target_status = row["status"]
        approved_action = None

        if req.decision_type == "APPROVE":
            target_status = validate_review_transition(row["status"], "RESOLVED")
            approved_action = row["suggested_action"] or "follow_up"
        elif req.decision_type == "REJECT":
            target_status = validate_review_transition(row["status"], "REJECTED")
            approved_action = "rejected"
        elif req.decision_type == "REQUEST_INFORMATION":
            target_status = validate_review_transition(row["status"], "AWAITING_INFORMATION")
            approved_action = "request_information"
        elif req.decision_type == "MANUAL_TAKEOVER":
            target_status = validate_review_transition(row["status"], "MANUAL_TAKEOVER")
            cancel_followups_for_lead(db, lid, reason="Manual takeover")
            approved_action = "manual_takeover"
        elif req.decision_type == "CLOSE_LEAD":
            target_status = validate_review_transition(row["status"], "CLOSED")
            repo.move(db, lid, "Closed")
            approved_action = "close"
        elif req.decision_type == "EDIT_AND_APPROVE":
            merged_fields = {**lead["fields"], **corrected}
            facts = Facts.model_validate(merged_fields)
            scored = evaluate(ScoreInput(facts=facts, budget_confirmed=facts.budget_inr is not None))
            repo.record(db, lid, facts, scored.model_dump())
            save_score(db, lid, f"human-edit:{req.idempotency_key}", row["workflow_thread_id"], lead)
            target_status = validate_review_transition(row["status"], "RESOLVED")
            approved_action = scored.route
        elif req.decision_type == "RECLASSIFY":
            if req.new_classification is None:
                raise repo.Conflict("new_classification is required for RECLASSIFY")
            db.execute(
                "UPDATE leads SET score=?, updated=? WHERE id=?",
                (req.new_classification, repo.now(), lid),
            )
            corrected["classification"] = req.new_classification
            target_status = validate_review_transition(row["status"], "RESOLVED")
            approved_action = f"reclassified:{req.new_classification}"
        elif req.decision_type == "RESUME_AUTOMATION":
            target_status = validate_review_transition(row["status"], "RESOLVED")
            approved_action = "resume_automation"

        now = repo.now()
        resolved_at = now if target_status in ("RESOLVED", "REJECTED", "CLOSED") else row["resolved_at"]
        cur = db.execute(
            """UPDATE human_handover_tickets
               SET status=?, resolved_at=?, resolution_notes=?, version=version+1, updated_at=?
               WHERE id=? AND version=?""",
            (target_status, resolved_at, req.justification, now, ticket_id, req.expected_version),
        )
        if cur.rowcount == 0:
            raise repo.Conflict("Stale ticket version.")

        dec_cur = db.execute(
            """INSERT INTO human_review_decisions(
                   ticket_id, lead_id, reviewer_id, decision_type, previous_values,
                   corrected_values, justification, approved_action, idempotency_key, created_at
               ) VALUES(?,?,?,?,?,?,?,?,?,?)""",
            (
                ticket_id,
                lid,
                reviewer_id,
                req.decision_type,
                json.dumps(prev_values),
                json.dumps(corrected),
                req.justification,
                approved_action,
                req.idempotency_key,
                now,
            ),
        )
        notify(
            db,
            lead_id=lid,
            ticket_id=ticket_id,
            event_type="REVIEW_DECISION",
            recipient="sales-review-desk",
            message=f"Ticket #{ticket_id} decision: {req.decision_type}",
            idempotency_key=f"decision:{req.idempotency_key}",
        )
        repo.audit(db, lid, "human_review_decision", ticket_id=ticket_id, decision=req.decision_type, reviewer=reviewer_id)
        ticket = dict(db.execute("SELECT * FROM human_handover_tickets WHERE id=?", (ticket_id,)).fetchone())
        decision = dict(db.execute("SELECT * FROM human_review_decisions WHERE id=?", (dec_cur.lastrowid,)).fetchone())
        return {"ticket": ticket, "decision": decision, "duplicate": False}
