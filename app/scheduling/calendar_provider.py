"""Common calendar provider interface."""
from dataclasses import dataclass
from datetime import datetime
from typing import Protocol


@dataclass(frozen=True)
class CalendarEventResult:
    ok: bool
    provider: str
    mode: str
    event_ref: str | None
    conference_ref: str | None
    conference_status: str  # "none" | "pending" | "success" | "failure"
    meeting_url: str | None
    note: str
    error_code: str | None = None


class CalendarProvider(Protocol):
    name: str
    mode: str

    def is_configured(self) -> bool: ...

    def busy_intervals(
        self, start_utc: datetime, end_utc: datetime
    ) -> list[tuple[datetime, datetime]]: ...

    def create_event(
        self,
        *,
        booking_request_id: str,
        title: str,
        start_utc: datetime,
        end_utc: datetime,
        timezone_name: str,
    ) -> CalendarEventResult: ...

    def get_event(self, event_ref: str) -> CalendarEventResult | None: ...

    def reschedule_event(
        self, event_ref: str, start_utc: datetime, end_utc: datetime
    ) -> CalendarEventResult: ...

    def cancel_event(self, event_ref: str, reason: str) -> CalendarEventResult: ...
