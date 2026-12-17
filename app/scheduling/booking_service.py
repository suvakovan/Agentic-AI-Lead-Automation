"""Persistent booking state machine with conflict detection and reconciliation."""
from datetime import datetime, timedelta, timezone
from sqlite3 import Connection

from app.database import repository as repo
from app.guardrails.consent_manager import is_opted_out
from app.scheduling.availability import (
    AvailabilityConfig,
    generate_slots,
    parse_preferred_time,
    validate_slot,
)
from app.scheduling.calendar_provider import CalendarProvider

ALLOWED_TRANSITIONS: dict[str, set[str]] = {
    "NOT_STARTED": {"INVITATION_SENT", "TIME_REQUESTED", "HUMAN_REVIEW", "CANCELLED"},
    "INVITATION_SENT": {"AWAITING_CUSTOMER_REPLY", "TIME_REQUESTED", "HUMAN_REVIEW", "CANCELLED", "EXPIRED"},
    "AWAITING_CUSTOMER_REPLY": {"TIME_REQUESTED", "HUMAN_REVIEW", "CANCELLED", "EXPIRED"},
    "TIME_REQUESTED": {"CHECKING_AVAILABILITY", "HUMAN_REVIEW", "CANCELLED"},
    "CHECKING_AVAILABILITY": {"ALTERNATIVES_OFFERED", "AWAITING_CONFIRMATION", "BOOKING_IN_PROGRESS", "FAILED", "HUMAN_REVIEW"},
    "ALTERNATIVES_OFFERED": {"TIME_REQUESTED", "AWAITING_CONFIRMATION", "CANCELLED", "EXPIRED", "HUMAN_REVIEW"},
    "AWAITING_CONFIRMATION": {"BOOKING_IN_PROGRESS", "CANCELLED", "EXPIRED", "HUMAN_REVIEW"},
    "BOOKING_IN_PROGRESS": {"CONFERENCE_PENDING", "CONFIRMED", "SIMULATED_CONFIRMED", "FAILED", "HUMAN_REVIEW"},
    "CONFERENCE_PENDING": {"CONFIRMED", "FAILED", "CANCELLED", "HUMAN_REVIEW"},
    "CONFIRMED": {"RESCHEDULE_REQUESTED", "CANCELLED"},
    "SIMULATED_CONFIRMED": {"RESCHEDULE_REQUESTED", "CANCELLED"},
    "RESCHEDULE_REQUESTED": {"CHECKING_AVAILABILITY", "CONFIRMED", "SIMULATED_CONFIRMED", "CANCELLED", "FAILED"},
    "FAILED": {"HUMAN_REVIEW", "CANCELLED"},
    "HUMAN_REVIEW": {"CANCELLED", "AWAITING_CONFIRMATION"},
    "CANCELLED": set(),
    "EXPIRED": set(),
}


def transition(current: str, target: str) -> str:
    if target == current:
        return target
    if target not in ALLOWED_TRANSITIONS.get(current, set()):
        raise repo.Conflict(f"Invalid booking transition: {current} -> {target}")
    return target


class BookingService:
    def __init__(self, provider: CalendarProvider, config: AvailabilityConfig) -> None:
        self.provider = provider
        self.config = config

    def availability(
        self,
        *,
        now_utc: datetime | None = None,
        display_tz: str | None = None,
        limit: int = 3,
    ) -> list[dict]:
        ref_now = now_utc or datetime.now(timezone.utc)
        busy = self.provider.busy_intervals(
            ref_now, ref_now + timedelta(days=self.config.horizon_days + 1)
        )
        return [
            s.model_dump()
            for s in generate_slots(
                self.config, busy, now_utc=ref_now, display_tz=display_tz, limit=limit
            )
        ]

    def request_booking(
        self,
        db: Connection,
        *,
        lead_id: int,
        booking_request_id: str,
        preferred_time_text: str | None = None,
        start_at: str | None = None,
        timezone_name: str = "Asia/Kolkata",
        title: str | None = None,
        now_utc: datetime | None = None,
    ) -> dict:
        self._check_consent(db, lead_id)
        existing = db.execute(
            "SELECT * FROM meetings WHERE booking_request_id=?",
            (booking_request_id,),
        ).fetchone()
        if existing is not None:
            if existing["lead_id"] != lead_id:
                raise repo.Conflict("Booking reference belongs to another lead")
            return {**dict(existing), "duplicate": True, "alternatives": []}

        repo.lead_row(db, lead_id)
        ref_now = now_utc or datetime.now(timezone.utc)
        if start_at:
            start_utc = datetime.fromisoformat(start_at)
            if start_utc.tzinfo is None:
                return {"clarification": "Time zone is required.", "alternatives": [], "duplicate": False}
            start_utc = start_utc.astimezone(timezone.utc)
            tz_out = timezone_name
        elif preferred_time_text:
            start_utc, tz_out, clar = parse_preferred_time(
                preferred_time_text, now_utc=ref_now, default_tz=timezone_name
            )
            if clar or start_utc is None:
                return {"clarification": clar, "alternatives": [], "duplicate": False}
        else:
            return {"clarification": "Please share your preferred date, time and time zone.", "alternatives": [], "duplicate": False}

        end_utc = start_utc + timedelta(minutes=self.config.duration_minutes)
        busy = self.provider.busy_intervals(
            ref_now, ref_now + timedelta(days=self.config.horizon_days + 1)
        )
        ok, reason = validate_slot(start_utc, self.config, busy, now_utc=ref_now)
        if not ok:
            alts = [
                s.model_dump()
                for s in generate_slots(self.config, busy, now_utc=ref_now, display_tz=tz_out)
            ]
            return {
                "conflict": True,
                "reason": reason,
                "alternatives": alts,
                "duplicate": False,
            }

        now_iso = repo.now()
        meeting_title = title or f"Relay AI Consultation (#{lead_id})"
        res = self.provider.create_event(
            booking_request_id=booking_request_id,
            title=meeting_title,
            start_utc=start_utc,
            end_utc=end_utc,
            timezone_name=tz_out,
        )
        if not res.ok or res.conference_status == "failure":
            status = "FAILED"
            repo.issue(db, lead_id, "calendar", res.error_code or "ConferenceCreationFailed", 1)
        elif res.mode == "simulation":
            status = "SIMULATED_CONFIRMED"
        elif res.conference_status == "success" and res.meeting_url:
            status = "CONFIRMED"
        else:
            status = "CONFERENCE_PENDING"

        cur = db.execute(
            """INSERT INTO meetings(
                   lead_id, booking_request_id, provider, execution_mode, title,
                   start_at, end_at, timezone, status, calendar_event_ref,
                   conference_request_ref, meeting_url, cancellation_reason,
                   created_at, updated_at
               ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (
                lead_id,
                booking_request_id,
                res.provider,
                res.mode,
                meeting_title,
                start_utc.isoformat(),
                end_utc.isoformat(),
                tz_out,
                status,
                res.event_ref,
                res.conference_ref,
                res.meeting_url,
                None,
                now_iso,
                now_iso,
            ),
        )
        repo.audit(db, lead_id, "booking", status=status, provider=res.provider, ref=res.event_ref)
        row = dict(db.execute("SELECT * FROM meetings WHERE id=?", (cur.lastrowid,)).fetchone())
        row["duplicate"] = False
        row["alternatives"] = []
        row["note"] = res.note
        return row

    @staticmethod
    def _check_consent(db: Connection, lead_id: int) -> None:
        repo.lead_row(db, lead_id)
        if is_opted_out(db, lead_id):
            raise repo.Conflict("Booking blocked: customer opted out")

    def confirm_meeting(self, db: Connection, meeting_id: int) -> dict:
        row = db.execute("SELECT * FROM meetings WHERE id=?", (meeting_id,)).fetchone()
        if row is None:
            raise KeyError("Meeting not found")
        self._check_consent(db, row["lead_id"])
        current = row["status"]
        if current in ("CONFIRMED", "SIMULATED_CONFIRMED"):
            return dict(row)
        if current == "CONFERENCE_PENDING" and row["calendar_event_ref"]:
            ev = self.provider.get_event(row["calendar_event_ref"])
            if ev and ev.conference_status == "success" and ev.meeting_url:
                target = transition(current, "CONFIRMED")
                db.execute(
                    "UPDATE meetings SET status=?, meeting_url=?, updated_at=? WHERE id=?",
                    (target, ev.meeting_url, repo.now(), meeting_id),
                )
                return dict(db.execute("SELECT * FROM meetings WHERE id=?", (meeting_id,)).fetchone())
            if ev and ev.conference_status == "failure":
                db.execute("UPDATE meetings SET status='FAILED', updated_at=? WHERE id=?",
                           (repo.now(), meeting_id))
                repo.issue(db, row["lead_id"], "calendar", "ConferenceCreationFailed", 1)
                return dict(db.execute("SELECT * FROM meetings WHERE id=?", (meeting_id,)).fetchone())
            return dict(row)
        if row["execution_mode"] == "live" and not row["meeting_url"]:
            raise repo.Conflict("A verified conference link is required for confirmation")
        target = transition(current, "SIMULATED_CONFIRMED" if row["execution_mode"] == "simulation" else "CONFIRMED")
        db.execute(
            "UPDATE meetings SET status=?, updated_at=? WHERE id=?",
            (target, repo.now(), meeting_id),
        )
        return dict(db.execute("SELECT * FROM meetings WHERE id=?", (meeting_id,)).fetchone())

    def reschedule_meeting(
        self,
        db: Connection,
        meeting_id: int,
        *,
        preferred_time_text: str | None = None,
        start_at: str | None = None,
        timezone_name: str = "Asia/Kolkata",
        reason: str = "Rescheduled",
        now_utc: datetime | None = None,
    ) -> dict:
        row = db.execute("SELECT * FROM meetings WHERE id=?", (meeting_id,)).fetchone()
        if row is None:
            raise KeyError("Meeting not found")
        self._check_consent(db, row["lead_id"])
        transition(row["status"], "RESCHEDULE_REQUESTED")
        ref_now = now_utc or datetime.now(timezone.utc)
        if start_at:
            start_utc = datetime.fromisoformat(start_at)
            if start_utc.tzinfo is None:
                return {"clarification": "Time zone is required.", "alternatives": []}
            start_utc = start_utc.astimezone(timezone.utc)
            tz_out = timezone_name
        elif preferred_time_text:
            start_utc, tz_out, clar = parse_preferred_time(
                preferred_time_text, now_utc=ref_now, default_tz=timezone_name
            )
            if clar or start_utc is None:
                return {"clarification": clar, "alternatives": []}
        else:
            return {"clarification": "Please provide a new date and time.", "alternatives": []}

        end_utc = start_utc + timedelta(minutes=self.config.duration_minutes)
        busy = self.provider.busy_intervals(
            ref_now, ref_now + timedelta(days=self.config.horizon_days + 1)
        )
        ok, err = validate_slot(start_utc, self.config, busy, now_utc=ref_now)
        if not ok:
            return {
                "conflict": True,
                "reason": err,
                "alternatives": [
                    s.model_dump()
                    for s in generate_slots(self.config, busy, now_utc=ref_now, display_tz=tz_out)
                ],
            }
        if row["calendar_event_ref"]:
            res = self.provider.reschedule_event(row["calendar_event_ref"], start_utc, end_utc)
            if not res.ok:
                raise repo.Conflict("Calendar reschedule failed")
        new_status = "SIMULATED_CONFIRMED" if row["execution_mode"] == "simulation" else "CONFIRMED"
        db.execute(
            "UPDATE meetings SET start_at=?, end_at=?, timezone=?, status=?, updated_at=? WHERE id=?",
            (start_utc.isoformat(), end_utc.isoformat(), tz_out, new_status, repo.now(), meeting_id),
        )
        repo.audit(db, row["lead_id"], "booking_rescheduled", meeting_id=meeting_id, reason=reason[:120])
        return dict(db.execute("SELECT * FROM meetings WHERE id=?", (meeting_id,)).fetchone())

    def cancel_meeting(self, db: Connection, meeting_id: int, *, reason: str) -> dict:
        row = db.execute("SELECT * FROM meetings WHERE id=?", (meeting_id,)).fetchone()
        if row is None:
            raise KeyError("Meeting not found")
        target = transition(row["status"], "CANCELLED")
        if row["calendar_event_ref"]:
            self.provider.cancel_event(row["calendar_event_ref"], reason)
        db.execute(
            "UPDATE meetings SET status=?, cancellation_reason=?, updated_at=? WHERE id=?",
            (target, reason[:200], repo.now(), meeting_id),
        )
        repo.audit(db, row["lead_id"], "booking_cancelled", meeting_id=meeting_id, reason=reason[:120])
        return dict(db.execute("SELECT * FROM meetings WHERE id=?", (meeting_id,)).fetchone())
