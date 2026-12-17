"""Configurable working-hour availability engine and deterministic time parser."""
import re
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from app.config import Settings
from app.schemas.booking import AvailabilitySlot

TZ_ALIASES = {
    "ist": "Asia/Kolkata",
    "utc": "UTC",
    "gmt": "UTC",
    "est": "America/New_York",
    "pst": "America/Los_Angeles",
    "gst": "Asia/Dubai",
    "sgt": "Asia/Singapore",
}
WEEKDAYS = {
    "monday": 0, "tuesday": 1, "wednesday": 2, "thursday": 3,
    "friday": 4, "saturday": 5, "sunday": 6,
}
MONTHS = {
    "jan": 1, "january": 1, "feb": 2, "february": 2, "mar": 3, "march": 3,
    "apr": 4, "april": 4, "may": 5, "jun": 6, "june": 6,
    "jul": 7, "july": 7, "aug": 8, "august": 8, "sep": 9, "september": 9,
    "oct": 10, "october": 10, "nov": 11, "november": 11, "dec": 12, "december": 12,
}


@dataclass(frozen=True)
class AvailabilityConfig:
    business_timezone: str = "Asia/Kolkata"
    start_hour: int = 9
    end_hour: int = 18
    duration_minutes: int = 30
    buffer_minutes: int = 15
    min_notice_hours: int = 2
    horizon_days: int = 14
    max_alternatives: int = 3
    holidays: frozenset[date] = field(default_factory=frozenset)

    @classmethod
    def from_settings(cls, s: Settings) -> "AvailabilityConfig":
        return cls(
            business_timezone=s.business_timezone,
            start_hour=s.business_start_hour,
            end_hour=s.business_end_hour,
            duration_minutes=s.meeting_duration_minutes,
            buffer_minutes=s.meeting_buffer_minutes,
            min_notice_hours=s.minimum_booking_notice_hours,
            horizon_days=s.booking_horizon_days,
        )


def resolve_timezone(tz_name: str) -> ZoneInfo:
    key = TZ_ALIASES.get(tz_name.strip().lower(), tz_name.strip())
    try:
        return ZoneInfo(key)
    except ZoneInfoNotFoundError as exc:
        raise ValueError(f"Unsupported timezone: {tz_name}") from exc


def parse_preferred_time(
    text: str,
    *,
    now_utc: datetime,
    default_tz: str = "Asia/Kolkata",
) -> tuple[datetime | None, str, str | None]:
    """Parse customer time expressions into (start_utc, tz_name, clarification_reason)."""
    raw = text.strip()
    if not raw:
        return None, default_tz, "Please share a preferred date, time and time zone."

    # Resolve timezone if mentioned
    tz_name = default_tz
    tz_match = re.search(r"\b(IST|UTC|GMT|EST|PST|GST|SGT|Asia/[A-Za-z_]+|America/[A-Za-z_]+|Europe/[A-Za-z_]+)\b", raw, re.I)
    if tz_match:
        candidate = tz_match.group(1)
        try:
            resolve_timezone(candidate)
            tz_name = TZ_ALIASES.get(candidate.lower(), candidate)
        except ValueError:
            return None, default_tz, f"Unrecognized time zone '{candidate}'. Please specify a valid time zone such as IST or Asia/Kolkata."
    else:
        after_ampm = re.search(r"\b(?:am|pm)\s+([A-Za-z][A-Za-z0-9_/-]{1,30})\b", raw, re.I)
        if after_ampm:
            candidate = after_ampm.group(1)
            try:
                resolve_timezone(candidate)
                tz_name = candidate
            except ValueError:
                return None, default_tz, f"Unrecognized time zone '{candidate}'. Please specify a valid time zone such as IST or Asia/Kolkata."
    tz = resolve_timezone(tz_name)
    local_now = now_utc.astimezone(tz)

    # ISO-like date/time first
    iso_match = re.search(r"\b(\d{4}-\d{2}-\d{2})[T\s](\d{1,2}):(\d{2})\b", raw)
    if iso_match:
        d = date.fromisoformat(iso_match.group(1))
        dt = datetime.combine(d, time(int(iso_match.group(2)), int(iso_match.group(3))), tzinfo=tz)
        return dt.astimezone(timezone.utc), tz_name, None

    # Resolve date
    target_date: date | None = None
    lower = raw.lower()
    if "tomorrow" in lower:
        target_date = local_now.date() + timedelta(days=1)
    elif "today" in lower:
        target_date = local_now.date()
    else:
        wd_match = re.search(r"\b(?:(next)\s+)?(monday|tuesday|wednesday|thursday|friday|saturday|sunday)\b", lower)
        if wd_match:
            wanted = WEEKDAYS[wd_match.group(2)]
            delta = (wanted - local_now.weekday()) % 7
            if delta == 0 or wd_match.group(1):
                delta = delta or 7
            target_date = local_now.date() + timedelta(days=delta)
        else:
            dm_match = re.search(r"\b(\d{1,2})\s+(" + "|".join(MONTHS) + r")\b", lower)
            if dm_match:
                day = int(dm_match.group(1))
                month = MONTHS[dm_match.group(2)]
                year = local_now.year
                candidate = date(year, month, day)
                if candidate < local_now.date():
                    candidate = date(year + 1, month, day)
                target_date = candidate

    if target_date is None:
        return None, tz_name, "Please include a specific date (for example, 'Tomorrow at 3 PM IST' or '2026-12-20 15:00 IST')."

    # Resolve time
    t_match = re.search(r"\b(\d{1,2})(?::(\d{2}))?\s*(am|pm)\b", lower)
    if t_match:
        hour = int(t_match.group(1))
        minute = int(t_match.group(2) or 0)
        ampm = t_match.group(3)
        if hour < 1 or hour > 12 or minute > 59:
            return None, tz_name, "Please provide a valid time (for example, '3:00 PM IST')."
        if ampm == "pm" and hour != 12:
            hour += 12
        elif ampm == "am" and hour == 12:
            hour = 0
        dt = datetime.combine(target_date, time(hour, minute), tzinfo=tz)
        return dt.astimezone(timezone.utc), tz_name, None

    if "afternoon" in lower or "morning" in lower or "evening" in lower:
        return None, tz_name, "Please specify an exact time with AM or PM (for example, '3:00 PM IST')."

    t24_match = re.search(r"\b(\d{1,2}):(\d{2})\b", lower)
    if t24_match:
        hour, minute = int(t24_match.group(1)), int(t24_match.group(2))
        if hour > 23 or minute > 59:
            return None, tz_name, "Please provide a valid time."
        dt = datetime.combine(target_date, time(hour, minute), tzinfo=tz)
        return dt.astimezone(timezone.utc), tz_name, None

    return None, tz_name, "Please specify a time with AM/PM (for example, '3 PM IST')."


def validate_slot(
    start_utc: datetime,
    cfg: AvailabilityConfig,
    busy: list[tuple[datetime, datetime]],
    *,
    now_utc: datetime,
) -> tuple[bool, str | None]:
    """Validate notice, horizon, working days/hours, holidays, and buffered conflicts."""
    if start_utc.tzinfo is None:
        return False, "TIMEZONE_REQUIRED"
    if start_utc <= now_utc:
        return False, "PAST_DATE"
    if start_utc < now_utc + timedelta(hours=cfg.min_notice_hours):
        return False, "INSUFFICIENT_NOTICE"
    if start_utc > now_utc + timedelta(days=cfg.horizon_days):
        return False, "BEYOND_HORIZON"

    biz_tz = resolve_timezone(cfg.business_timezone)
    local_start = start_utc.astimezone(biz_tz)
    local_end = (start_utc + timedelta(minutes=cfg.duration_minutes)).astimezone(biz_tz)
    if local_start.weekday() >= 5 or local_start.date() in cfg.holidays:
        return False, "NON_WORKING_DAY"

    work_start = datetime.combine(local_start.date(), time(cfg.start_hour, 0), tzinfo=biz_tz)
    work_end = datetime.combine(local_start.date(), time(cfg.end_hour, 0), tzinfo=biz_tz)
    if local_start < work_start or local_end > work_end:
        return False, "OUTSIDE_WORKING_HOURS"

    buf = timedelta(minutes=cfg.buffer_minutes)
    req_end = start_utc + timedelta(minutes=cfg.duration_minutes)
    for b_start, b_end in busy:
        if start_utc < (b_end + buf) and req_end > (b_start - buf):
            return False, "SLOT_CONFLICT"
    return True, None


def generate_slots(
    cfg: AvailabilityConfig,
    busy: list[tuple[datetime, datetime]],
    *,
    now_utc: datetime,
    display_tz: str | None = None,
    limit: int | None = None,
) -> list[AvailabilitySlot]:
    """Generate deterministic verified available slots within the business horizon."""
    biz_tz = resolve_timezone(cfg.business_timezone)
    out_tz = resolve_timezone(display_tz or cfg.business_timezone)
    out_tz_name = display_tz or cfg.business_timezone
    max_slots = limit if limit is not None else cfg.max_alternatives
    slots: list[AvailabilitySlot] = []

    start_date = now_utc.astimezone(biz_tz).date()
    step = timedelta(minutes=cfg.duration_minutes + cfg.buffer_minutes)
    for day_offset in range(cfg.horizon_days + 1):
        d = start_date + timedelta(days=day_offset)
        if d.weekday() >= 5 or d in cfg.holidays:
            continue
        cursor = datetime.combine(d, time(cfg.start_hour, 0), tzinfo=biz_tz)
        end_of_day = datetime.combine(d, time(cfg.end_hour, 0), tzinfo=biz_tz)
        while cursor + timedelta(minutes=cfg.duration_minutes) <= end_of_day:
            cand_utc = cursor.astimezone(timezone.utc)
            ok, _ = validate_slot(cand_utc, cfg, busy, now_utc=now_utc)
            if ok:
                cand_end = cand_utc + timedelta(minutes=cfg.duration_minutes)
                local_disp = cand_utc.astimezone(out_tz).strftime("%Y-%m-%d %I:%M %p")
                slots.append(
                    AvailabilitySlot(
                        start_at=cand_utc.isoformat(),
                        end_at=cand_end.isoformat(),
                        timezone=out_tz_name,
                        display=local_disp,
                    )
                )
                if len(slots) >= max_slots:
                    return slots
            cursor += step
    return slots
