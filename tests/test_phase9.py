"""Phase 9 Human-in-the-Loop, assignment, RBAC, feedback, and analytics tests."""
from datetime import datetime, timedelta, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from uuid import uuid4

from fastapi.testclient import TestClient

from app.config import Settings
from app.database.repository import Conflict
from app.engine import Engine
from app.extract import Extractor
from app.main import create
from app.policies.handover_policy import classify_priority
from app.policies.review_transitions import validate_review_transition
from app.schema import Website
from app.schemas.feedback import FeedbackCreate
from app.schemas.handover import ReviewDecisionRequest
from app.schemas.representative import AvailabilityUpdate, RepresentativeCreate
from app.services.assignment_service import SalesAssignmentService
from app.services.feedback_service import FeedbackService
from app.services.handover_analytics import handover_analytics
from app.services.handover_service import HandoverService
from app.services.review_service import ReviewService
from scripts.seed_representatives import seed_reps


def web(sid: str, text: str, *, email: str | None = None) -> Website:
    return Website(
        submission_id=sid,
        form={"name": f"User {sid}", "email": email or f"{sid}@example.test", "message": text},
    )


class Phase9HitlTests(TestCase):
    def test_priority_transitions_and_sla_escalation(self):
        self.assertEqual(classify_priority("legal_threat"), "P0")
        self.assertEqual(classify_priority("human_requested"), "P1")
        self.assertEqual(classify_priority("low_confidence"), "P2")
        self.assertEqual(classify_priority("routine_check"), "P3")

        with self.assertRaises(Conflict):
            validate_review_transition("PENDING", "RESOLVED")
        with self.assertRaises(Conflict):
            validate_review_transition("CLOSED", "IN_REVIEW")

        with TemporaryDirectory() as tmp:
            eng = Engine(Path(tmp) / "hitl.db", Extractor(mode="offline", settings=Settings()))
            handover = HandoverService()
            # Empty analytics safe
            empty_stats = eng.transact("empty-stats", lambda db: handover_analytics(db))
            self.assertEqual(empty_stats["total_handovers"], 0)
            self.assertIsNone(empty_stats["avg_resolution_minutes"])

            # No reps -> stays PENDING
            lead = eng.ingest(web("h-1", "My lawyer will sue you in court."))
            t1 = eng.transact("t1", lambda db: handover.create_or_reuse_ticket(
                db, lead_id=lead["id"], reason_code="legal_threat", reason_description="Legal threat"
            ))
            self.assertEqual((t1["priority"], t1["status"]), ("P0", "PENDING"))

            # Duplicate handover prevented
            t1_dup = eng.transact("t1-dup", lambda db: handover.create_or_reuse_ticket(
                db, lead_id=lead["id"], reason_code="legal_threat", reason_description="Legal threat"
            ))
            self.assertTrue(t1_dup["duplicate"])

            # Overdue SLA escalation emits once
            future = datetime.now(timezone.utc) + timedelta(minutes=10)
            esc1 = eng.transact("esc1", lambda db: handover.escalate_overdue_tickets(db, now_utc=future))
            esc2 = eng.transact("esc2", lambda db: handover.escalate_overdue_tickets(db, now_utc=future))
            self.assertEqual(len(esc1), 1)
            self.assertEqual(len(esc2), 0)

    def test_assignment_concurrency_and_review_decisions(self):
        with TemporaryDirectory() as tmp:
            eng = Engine(Path(tmp) / "assign.db", Extractor(mode="offline", settings=Settings()))
            seed_reps(eng)
            assign = SalesAssignmentService()
            handover = HandoverService(assign)
            review = ReviewService()

            lead = eng.ingest(web("a-1", "Need a website in 10 days. Speak to a human."))
            t = eng.transact("t-a1", lambda db: handover.create_or_reuse_ticket(
                db, lead_id=lead["id"], reason_code="human_requested", reason_description="Human requested", auto_assign=False
            ))
            self.assertEqual(t["status"], "PENDING")

            # First claim succeeds, second claim with stale version fails
            claimed = eng.transact("c1", lambda db: assign.claim_ticket(db, ticket_id=t["id"], rep_id=2, expected_version=1))
            self.assertEqual(claimed["assigned_to"], 2)
            with self.assertRaises(Conflict):
                eng.transact("c2", lambda db: assign.claim_ticket(db, ticket_id=t["id"], rep_id=1, expected_version=1))

            # Accept -> EDIT_AND_APPROVE -> duplicate idempotency_key -> opt-out blocks resume
            acc = eng.transact("acc", lambda db: review.accept_ticket(db, ticket_id=t["id"], reviewer_id="diya", expected_version=claimed["version"]))
            dec = eng.transact("dec", lambda db: review.submit_decision(
                db, ticket_id=t["id"], reviewer_id="diya",
                req=ReviewDecisionRequest(
                    expected_version=acc["version"],
                    decision_type="EDIT_AND_APPROVE",
                    justification="Confirmed website project with INR 150000 budget in 10 days",
                    corrected_fields={"need": "website", "intent": "project", "budget_inr": 150000, "timeline_days": 10, "risk": "normal"},
                    idempotency_key="dec-1",
                ),
            ))
            self.assertEqual(dec["ticket"]["status"], "RESOLVED")
            self.assertEqual(eng.get(lead["id"])["points"], 90)

            dup = eng.transact("dec-dup", lambda db: review.submit_decision(
                db, ticket_id=t["id"], reviewer_id="diya",
                req=ReviewDecisionRequest(
                    expected_version=99,
                    decision_type="EDIT_AND_APPROVE",
                    justification="Duplicate",
                    idempotency_key="dec-1",
                ),
            ))
            self.assertTrue(dup["duplicate"])

            # Opt-out during review blocks RESUME_AUTOMATION
            lead_opt = eng.ingest(web("opt-r", "Need website. Speak to a human.", email="optr@example.test"))
            t_opt = eng.transact("t-opt", lambda db: handover.create_or_reuse_ticket(
                db, lead_id=lead_opt["id"], reason_code="human_requested", reason_description="Human"
            ))
            eng.ingest(web("opt-r2", "Stop contacting me.", email="optr@example.test"))
            with self.assertRaises(Conflict):
                eng.transact("res-opt", lambda db: review.submit_decision(
                    db, ticket_id=t_opt["id"], reviewer_id="admin",
                    req=ReviewDecisionRequest(
                        expected_version=t_opt["version"],
                        decision_type="RESUME_AUTOMATION",
                        justification="Try resume",
                        idempotency_key="res-opt-1",
                    ),
                ))

    def test_feedback_and_phase9_api_rbac(self):
        with TemporaryDirectory() as tmp:
            key = uuid4().hex
            cfg = Settings(
                mode="offline",
                database_path=str(Path(tmp) / "api.db"),
                workflow_reviewer_token=key,
                log_level="CRITICAL",
            )
            with TestClient(create(settings=cfg)) as client:
                self.assertEqual(client.get("/api/v1/handovers").status_code, 401)

                admin_h = {"Authorization": f"Bearer {key}", "X-Reviewer-Role": "ADMIN", "X-Reviewer-Id": "admin-1"}
                rep_h = {"Authorization": f"Bearer {key}", "X-Reviewer-Role": "SALES_REP", "X-Reviewer-Id": "rep-1"}

                # SALES_REP cannot create representatives -> 403
                rep_payload = {
                    "full_name": "Test Rep",
                    "email": "test.rep@relay-demo.test",
                    "role": "SALES_REP",
                    "department": "Sales",
                    "expertise": "Website Development",
                    "maximum_active_leads": 5,
                }
                self.assertEqual(client.post("/api/v1/representatives", headers=rep_h, json=rep_payload).status_code, 403)
                created_rep = client.post("/api/v1/representatives", headers=admin_h, json=rep_payload)
                self.assertEqual(created_rep.status_code, 200)
                rid = created_rep.json()["id"]

                self.assertEqual(
                    client.patch(f"/api/v1/representatives/{rid}/availability", headers=rep_h, json={"availability_status": "BUSY", "is_active": True}).status_code,
                    200,
                )
                self.assertEqual(client.get(f"/api/v1/representatives/{rid}/workload", headers=rep_h).status_code, 200)

                # Feedback + insufficient_data analysis
                lead = client.post("/webhooks/website", json=web("fb-1", "Need a website.").model_dump(mode="json")).json()
                lid = lead["lead_id"]
                fb = client.post(f"/api/v1/leads/{lid}/feedback", headers=rep_h, json={
                    "human_classification": "Warm",
                    "feedback_type": "VERIFIED",
                    "feedback_reason": "Matches Warm criteria",
                    "customer_outcome": "QUALIFIED",
                })
                self.assertEqual(fb.status_code, 200)
                self.assertEqual(client.get("/api/v1/feedback/summary", headers=admin_h).json()["total_feedback"], 1)
                self.assertEqual(client.get("/api/v1/analytics/handovers", headers=admin_h).status_code, 200)
                self.assertEqual(client.get("/api/v1/analytics/representatives", headers=admin_h).status_code, 200)
                self.assertEqual(client.get("/api/v1/analytics/human-feedback", headers=admin_h).status_code, 200)

            eng = Engine(Path(tmp) / "api.db", Extractor(mode="offline", settings=cfg))
            analysis = eng.transact("an", lambda db: FeedbackService().analyze_for_scoring_improvement(db, min_samples=10))
            self.assertEqual(analysis["status"], "insufficient_data")
