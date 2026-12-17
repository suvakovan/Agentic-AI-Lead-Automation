"""Optional Google Calendar & Google Meet adapter (never activates without credentials)."""
from datetime import datetime
from pathlib import Path
from uuid import uuid4

from app.config import Settings
from app.scheduling.calendar_provider import CalendarEventResult


class GoogleCalendarProvider:
    name = "google_calendar"
    mode = "live"

    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    def is_configured(self) -> bool:
        s = self.settings
        return bool(
            s.calendar_mode == "google"
            and s.google_credentials_path
            and s.google_token_path
            and Path(s.google_credentials_path).is_file()
            and Path(s.google_token_path).is_file()
        )

    def _service(self):
        if not self.is_configured():
            raise RuntimeError("Google Calendar credentials are not configured.")
        from google.oauth2.credentials import Credentials
        from googleapiclient.discovery import build

        creds = Credentials.from_authorized_user_file(
            self.settings.google_token_path,
            scopes=["https://www.googleapis.com/auth/calendar.events", "https://www.googleapis.com/auth/calendar.readonly"],
        )
        return build("calendar", "v3", credentials=creds, cache_discovery=False)

    def busy_intervals(
        self, start_utc: datetime, end_utc: datetime
    ) -> list[tuple[datetime, datetime]]:
        svc = self._service()
        body = {
            "timeMin": start_utc.isoformat(),
            "timeMax": end_utc.isoformat(),
            "items": [{"id": self.settings.google_calendar_id}],
        }
        res = svc.freebusy().query(body=body).execute()
        busy = res.get("calendars", {}).get(self.settings.google_calendar_id, {}).get("busy", [])
        return [
            (datetime.fromisoformat(b["start"]), datetime.fromisoformat(b["end"]))
            for b in busy
        ]

    @staticmethod
    def _parse_conference(event: dict) -> tuple[str, str | None]:
        conf = event.get("conferenceData") or {}
        status = ((conf.get("createRequest") or {}).get("status") or {}).get("statusCode", "none")
        if status == "success":
            for ep in conf.get("entryPoints", []):
                if ep.get("entryPointType") == "video" and ep.get("uri"):
                    return "success", ep["uri"]
            return "pending", None
        if status in ("pending", "failure"):
            return status, None
        return "none", None

    def create_event(
        self,
        *,
        booking_request_id: str,
        title: str,
        start_utc: datetime,
        end_utc: datetime,
        timezone_name: str,
    ) -> CalendarEventResult:
        if not self.is_configured():
            return CalendarEventResult(
                ok=False,
                provider=self.name,
                mode=self.mode,
                event_ref=None,
                conference_ref=None,
                conference_status="failure",
                meeting_url=None,
                note="Google Calendar credentials unavailable.",
                error_code="google_not_configured",
            )
        conf_req_id = f"relay-{booking_request_id}-{uuid4().hex[:8]}"
        body = {
            "summary": title,
            "start": {"dateTime": start_utc.isoformat(), "timeZone": timezone_name},
            "end": {"dateTime": end_utc.isoformat(), "timeZone": timezone_name},
            "conferenceData": {
                "createRequest": {
                    "requestId": conf_req_id,
                    "conferenceSolutionKey": {"type": "hangoutsMeet"},
                }
            },
        }
        try:
            svc = self._service()
            ev = svc.events().insert(
                calendarId=self.settings.google_calendar_id,
                body=body,
                conferenceDataVersion=1,
            ).execute()
            c_status, url = self._parse_conference(ev)
            return CalendarEventResult(
                ok=True,
                provider=self.name,
                mode=self.mode,
                event_ref=ev.get("id"),
                conference_ref=conf_req_id,
                conference_status=c_status,
                meeting_url=url,
                note="Google Calendar event created.",
            )
        except Exception as exc:
            return CalendarEventResult(
                ok=False,
                provider=self.name,
                mode=self.mode,
                event_ref=None,
                conference_ref=conf_req_id,
                conference_status="failure",
                meeting_url=None,
                note="Google Calendar API error.",
                error_code=type(exc).__name__,
            )

    def get_event(self, event_ref: str) -> CalendarEventResult | None:
        if not self.is_configured():
            return None
        svc = self._service()
        ev = svc.events().get(
            calendarId=self.settings.google_calendar_id, eventId=event_ref
        ).execute()
        c_status, url = self._parse_conference(ev)
        return CalendarEventResult(
            ok=True,
            provider=self.name,
            mode=self.mode,
            event_ref=ev.get("id"),
            conference_ref=None,
            conference_status=c_status,
            meeting_url=url,
            note="Google Calendar event retrieved.",
        )

    def reschedule_event(
        self, event_ref: str, start_utc: datetime, end_utc: datetime
    ) -> CalendarEventResult:
        svc = self._service()
        ev = svc.events().patch(
            calendarId=self.settings.google_calendar_id,
            eventId=event_ref,
            body={
                "start": {"dateTime": start_utc.isoformat()},
                "end": {"dateTime": end_utc.isoformat()},
            },
        ).execute()
        c_status, url = self._parse_conference(ev)
        return CalendarEventResult(
            ok=True,
            provider=self.name,
            mode=self.mode,
            event_ref=ev.get("id"),
            conference_ref=None,
            conference_status=c_status,
            meeting_url=url,
            note="Google Calendar event rescheduled.",
        )

    def cancel_event(self, event_ref: str, reason: str) -> CalendarEventResult:
        svc = self._service()
        svc.events().delete(
            calendarId=self.settings.google_calendar_id, eventId=event_ref
        ).execute()
        return CalendarEventResult(
            ok=True,
            provider=self.name,
            mode=self.mode,
            event_ref=event_ref,
            conference_ref=None,
            conference_status="none",
            meeting_url=None,
            note=f"Google Calendar event cancelled: {reason[:100]}",
        )
