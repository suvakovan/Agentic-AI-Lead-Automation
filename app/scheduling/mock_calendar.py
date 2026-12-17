"""SQLite-backed deterministic mock calendar provider."""
from collections.abc import Callable
from contextlib import closing
from datetime import datetime
from sqlite3 import Connection
from uuid import uuid4

from app.scheduling.calendar_provider import CalendarEventResult


def _no_op() -> None:
    pass


class MockCalendarProvider:
    name = "mock_calendar"
    mode = "simulation"

    def __init__(
        self,
        db_factory: Callable[[], Connection],
        *,
        fail_hook: Callable[[], None] = _no_op,
    ) -> None:
        self.db_factory = db_factory
        self.fail_hook = fail_hook

    def is_configured(self) -> bool:
        return True

    def busy_intervals(
        self, start_utc: datetime, end_utc: datetime
    ) -> list[tuple[datetime, datetime]]:
        with closing(self.db_factory()) as db:
            rows = db.execute(
                """SELECT start_at, end_at FROM meetings
                   WHERE status IN ('BOOKING_IN_PROGRESS', 'CONFERENCE_PENDING', 'CONFIRMED', 'SIMULATED_CONFIRMED')
                   AND end_at > ? AND start_at < ?""",
                (start_utc.isoformat(), end_utc.isoformat()),
            ).fetchall()
        return [
            (datetime.fromisoformat(r["start_at"]), datetime.fromisoformat(r["end_at"]))
            for r in rows
        ]

    def create_event(
        self,
        *,
        booking_request_id: str,
        title: str,
        start_utc: datetime,
        end_utc: datetime,
        timezone_name: str,
    ) -> CalendarEventResult:
        try:
            self.fail_hook()
        except Exception as exc:
            return CalendarEventResult(
                ok=False,
                provider=self.name,
                mode=self.mode,
                event_ref=None,
                conference_ref=None,
                conference_status="failure",
                meeting_url=None,
                note="Simulation calendar failed.",
                error_code=type(exc).__name__,
            )
        ref = f"SIM-MEETING-{uuid4().hex[:8].upper()}"
        return CalendarEventResult(
            ok=True,
            provider=self.name,
            mode=self.mode,
            event_ref=ref,
            conference_ref=None,
            conference_status="none",
            meeting_url=None,
            note="Simulation only — no external calendar event created.",
        )

    def get_event(self, event_ref: str) -> CalendarEventResult | None:
        with closing(self.db_factory()) as db:
            row = db.execute(
                "SELECT * FROM meetings WHERE calendar_event_ref=?", (event_ref,)
            ).fetchone()
        if row is None:
            return None
        return CalendarEventResult(
            ok=True,
            provider=self.name,
            mode=self.mode,
            event_ref=row["calendar_event_ref"],
            conference_ref=row["conference_request_ref"],
            conference_status="none",
            meeting_url=row["meeting_url"],
            note="Simulation only — no external calendar event created.",
        )

    def reschedule_event(
        self, event_ref: str, start_utc: datetime, end_utc: datetime
    ) -> CalendarEventResult:
        try:
            self.fail_hook()
        except Exception as exc:
            return CalendarEventResult(
                ok=False,
                provider=self.name,
                mode=self.mode,
                event_ref=event_ref,
                conference_ref=None,
                conference_status="failure",
                meeting_url=None,
                note="Simulation reschedule failed.",
                error_code=type(exc).__name__,
            )
        return CalendarEventResult(
            ok=True,
            provider=self.name,
            mode=self.mode,
            event_ref=event_ref,
            conference_ref=None,
            conference_status="none",
            meeting_url=None,
            note="Simulation only — no external calendar event created.",
        )

    def cancel_event(self, event_ref: str, reason: str) -> CalendarEventResult:
        return CalendarEventResult(
            ok=True,
            provider=self.name,
            mode=self.mode,
            event_ref=event_ref,
            conference_ref=None,
            conference_status="none",
            meeting_url=None,
            note="Simulation only — no external calendar event cancelled.",
        )
