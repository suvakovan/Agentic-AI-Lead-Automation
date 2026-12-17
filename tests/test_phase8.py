"""Phase 8 unit and integration tests: booking, conversations, delivery, scheduling, and APIs."""
from datetime import datetime, timedelta, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from uuid import uuid4

from fastapi.testclient import TestClient

from app.actions.action_router import ActionRouter
from app.actions.followup_action import run_due_followups, schedule_followup_reminder
from app.config import Settings
from app.database.repository import Conflict
from app.engine import Engine
from app.extract import Extractor
from app.main import create
from app.messaging.template_manager import render_template
from app.scheduling.availability import AvailabilityConfig, parse_preferred_time, validate_slot
from app.scheduling.booking_service import transition
from app.scheduling.google_calendar import GoogleCalendarProvider
from app.schema import Website

# Fixed Wednesday 2026-12-16 09:00 UTC (14:30 IST) for deterministic tests
NOW_UTC = datetime(2026, 12, 16, 9, 0, tzinfo=timezone.utc)


def web(sid: str, text: str, *, email: str | None = None) -> Website:
    return Website(
        submission_id=sid,
        form={"name": f"User {sid}", "email": email or f"{sid}@example.test", "message": text},
    )


class Phase8ActionTests(TestCase):
    def test_availability_parser_and_slot_rules(self):
        cfg = AvailabilityConfig()
        dt, tz, clar = parse_preferred_time("Tomorrow at 3 PM IST", now_utc=NOW_UTC)
        self.assertIsNone(clar)
        self.assertEqual(tz, "Asia/Kolkata")
        self.assertTrue(validate_slot(dt, cfg, [], now_utc=NOW_UTC)[0])

        # Ambiguous time -> clarification
        dt_amb, _, clar_amb = parse_preferred_time("Friday afternoon", now_utc=NOW_UTC)
        self.assertIsNone(dt_amb)
        self.assertIsNotNone(clar_amb)

        # Invalid timezone -> clarification
        dt_tz, _, clar_tz = parse_preferred_time("Tomorrow at 3 PM MARS", now_utc=NOW_UTC)
        self.assertIsNone(dt_tz)
        self.assertIsNotNone(clar_tz)

        # Past date, weekend, outside working hours
        self.assertEqual(validate_slot(NOW_UTC - timedelta(hours=1), cfg, [], now_utc=NOW_UTC), (False, "PAST_DATE"))
        # Saturday 2026-12-19 10:00 IST = 04:30 UTC
        sat = datetime(2026, 12, 19, 4, 30, tzinfo=timezone.utc)
        self.assertEqual(validate_slot(sat, cfg, [], now_utc=NOW_UTC), (False, "NON_WORKING_DAY"))
        # Thursday 2026-12-17 20:00 IST = 14:30 UTC (after 18:00 IST)
        late = datetime(2026, 12, 17, 14, 30, tzinfo=timezone.utc)
        self.assertEqual(validate_slot(late, cfg, [], now_utc=NOW_UTC), (False, "OUTSIDE_WORKING_HOURS"))

    def test_booking_state_machine_and_conflicts(self):
        with self.assertRaises(Conflict):
            transition("CANCELLED", "CONFIRMED")
        with self.assertRaises(Conflict):
            transition("FAILED", "CONFIRMED")
        self.assertEqual(transition("SIMULATED_CONFIRMED", "RESCHEDULE_REQUESTED"), "RESCHEDULE_REQUESTED")

        with TemporaryDirectory() as tmp:
            eng = Engine(Path(tmp) / "crm.db", Extractor(mode="offline", settings=Settings()))
            router = ActionRouter(eng)
            lead = eng.ingest(web("h1", "I am the founder. Need an ecommerce website in 15 days. Budget INR 150000."))
            lid = lead["id"]

            def book(req_id: str, when_text: str):
                return eng.transact(req_id, lambda db: router.booking.request_booking(
                    db, lead_id=lid, booking_request_id=req_id, preferred_time_text=when_text, now_utc=NOW_UTC
                ))

            # Book Tomorrow at 3 PM IST
            b1 = book("req-1", "Tomorrow at 3 PM IST")
            self.assertEqual(b1["status"], "SIMULATED_CONFIRMED")
            self.assertTrue(b1["calendar_event_ref"].startswith("SIM-MEETING-"))
            self.assertIsNone(b1["meeting_url"])

            # Duplicate booking_request_id -> no duplicate meeting
            dup = book("req-1", "Tomorrow at 3 PM IST")
            self.assertTrue(dup["duplicate"])

            # Conflicting slot -> offers up to 3 verified alternatives
            lead2 = eng.ingest(web("h2", "Need website in 10 days. Budget INR 100000."))
            conflict = eng.transact("req-2", lambda db: router.booking.request_booking(
                db, lead_id=lead2["id"], booking_request_id="req-2", preferred_time_text="Tomorrow at 3 PM IST", now_utc=NOW_UTC
            ))
            self.assertTrue(conflict["conflict"])
            self.assertEqual(conflict["reason"], "SLOT_CONFLICT")
            self.assertTrue(1 <= len(conflict["alternatives"]) <= 3)

            # Reschedule & Cancel
            resched = eng.transact("resched-1", lambda db: router.booking.reschedule_meeting(
                db, b1["id"], preferred_time_text="Tomorrow at 5 PM IST", now_utc=NOW_UTC
            ))
            self.assertEqual(resched["status"], "SIMULATED_CONFIRMED")
            cancelled = eng.transact("cancel-1", lambda db: router.booking.cancel_meeting(
                db, b1["id"], reason="Customer postponed"
            ))
            self.assertEqual(cancelled["status"], "CANCELLED")

    def test_templates_delivery_and_scheduled_followups(self):
        body, spec = render_template("meeting_invitation", {"service": "website"})
        self.assertIn("website", body)
        self.assertEqual(spec.template_id, "meeting_invitation")
        with self.assertRaises(ValueError):
            render_template("meeting_invitation", {})
        with self.assertRaises(ValueError):
            render_template("meeting_invitation", {"service": "{bad}"})
        with self.assertRaises(ValueError):
            render_template("meeting_invitation", {"service": "website 100% guarantee"})

        with TemporaryDirectory() as tmp:
            eng = Engine(Path(tmp) / "crm.db", Extractor(mode="offline", settings=Settings()))
            router = ActionRouter(eng)
            warm = eng.ingest(web("w1", "I am interested in building an AI chatbot."))
            lid = warm["id"]

            # Schedule a 24h reminder and run it with a controlled future clock
            sched = eng.transact("sched-1", lambda db: schedule_followup_reminder(
                db, lead_id=lid, delay_hours=24, max_reminders=1, idempotency_key="rem-w1", now_utc=NOW_UTC
            ))
            self.assertEqual(sched["status"], "PENDING")
            ran = eng.transact("run-due", lambda db: run_due_followups(
                db, router.delivery, now_utc=NOW_UTC + timedelta(hours=25)
            ))
            self.assertEqual(len(ran), 1)
            self.assertEqual(ran[0]["status"], "EXECUTED")

            # Opt-out cancels pending reminders and blocks future sends
            warm2 = eng.ingest(web("w2", "Need a website."))
            eng.transact("sched-2", lambda db: schedule_followup_reminder(
                db, lead_id=warm2["id"], delay_hours=24, max_reminders=1, idempotency_key="rem-w2", now_utc=NOW_UTC
            ))
            eng.transact("reply-opt", lambda db: router.process_reply(
                db, lead_id=warm2["id"], channel="website", text="Stop contacting me.", event_id="ev-opt", now_utc=NOW_UTC
            ))
            ran2 = eng.transact("run-due-2", lambda db: run_due_followups(
                db, router.delivery, now_utc=NOW_UTC + timedelta(hours=25)
            ))
            self.assertEqual(ran2, [])

    def test_google_calendar_unconfigured_and_phase8_apis(self):
        gcal = GoogleCalendarProvider(Settings())
        self.assertFalse(gcal.is_configured())

        with TemporaryDirectory() as tmp:
            key = uuid4().hex
            cfg = Settings(
                mode="offline",
                database_path=str(Path(tmp) / "crm.db"),
                workflow_reviewer_token=key,
                log_level="CRITICAL",
            )
            with TestClient(create(settings=cfg)) as client:
                self.assertEqual(client.get("/api/v1/integrations/calendar/status").status_code, 401)
                headers = {"Authorization": f"Bearer {key}"}

                cal_st = client.get("/api/v1/integrations/calendar/status", headers=headers).json()
                self.assertEqual(cal_st["mode"], "simulation")
                msg_st = client.get("/api/v1/integrations/messaging/status", headers=headers).json()
                self.assertEqual(msg_st["mode"], "simulation")

                # Availability static route works and does not collide with /{meeting_id}
                avail = client.get("/api/v1/meetings/availability", headers=headers)
                self.assertEqual(avail.status_code, 200)
                self.assertTrue(len(avail.json()) >= 1)

                # Create Hot lead, start conversation, reply with slot, verify booking & message APIs
                lead = client.post("/webhooks/website", json=web("api-h1", "Need website in 15 days. Budget INR 150000.").model_dump(mode="json")).json()
                lid = lead["lead_id"]
                slot = avail.json()[0]["start_at"]
                req = client.post("/api/v1/meetings/request", headers=headers, json={
                    "lead_id": lid,
                    "booking_request_id": "api-book-1",
                    "start_at": slot,
                    "timezone": "Asia/Kolkata",
                })
                self.assertEqual(req.status_code, 200)
                mid = req.json()["id"]
                self.assertEqual(client.get(f"/api/v1/meetings/{mid}", headers=headers).status_code, 200)
                self.assertEqual(client.post(f"/api/v1/meetings/{mid}/confirm", headers=headers).status_code, 200)
                self.assertEqual(client.post(f"/api/v1/meetings/{mid}/cancel", headers=headers, json={"reason": "Done"}).status_code, 200)

                prev = client.post("/api/v1/messages/preview", headers=headers, json={
                    "template_id": "meeting_invitation",
                    "variables": {"service": "website"},
                })
                self.assertEqual(prev.status_code, 200)
                self.assertIn("website", prev.json()["content"])
