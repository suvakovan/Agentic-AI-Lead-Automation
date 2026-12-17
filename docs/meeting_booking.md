# Meeting Booking & Availability Engine (Phase 8)

## 1. Working-Hour Policy (`app/scheduling/availability.py`)

- **Business Timezone:** `Asia/Kolkata`
- **Working Days:** Monday to Friday (excluding configured holidays)
- **Working Hours:** `09:00` to `18:00`
- **Duration & Buffer:** `30` minutes duration, `15` minutes buffer
- **Notice & Horizon:** `2` hours minimum notice, `14` days maximum horizon
- **Alternatives:** Up to `3` verified available slots offered on conflict

## 2. Booking State Machine (`app/scheduling/booking_service.py`)

```mermaid
stateDiagram-v2
    [*] --> NOT_STARTED
    NOT_STARTED --> INVITATION_SENT
    INVITATION_SENT --> TIME_REQUESTED
    TIME_REQUESTED --> CHECKING_AVAILABILITY
    CHECKING_AVAILABILITY --> SIMULATED_CONFIRMED: Simulation slot available
    CHECKING_AVAILABILITY --> CONFIRMED: Live slot available
    CHECKING_AVAILABILITY --> ALTERNATIVES_OFFERED: Conflict
    CHECKING_AVAILABILITY --> FAILED: Provider error
    SIMULATED_CONFIRMED --> RESCHEDULE_REQUESTED
    CONFIRMED --> RESCHEDULE_REQUESTED
    RESCHEDULE_REQUESTED --> SIMULATED_CONFIRMED
    SIMULATED_CONFIRMED --> CANCELLED
    CONFIRMED --> CANCELLED
```

## 3. Simulation vs Live Mode

- **Simulation (`MockCalendarProvider`):** Default mode. Persists reservations in SQLite `meetings`, generates `SIM-MEETING-*` references, detects buffered conflicts, and displays `"Simulation only — no external calendar event created."` Never generates fake Google Meet URLs.
- **Live (`GoogleCalendarProvider`):** Activated only when `CALENDAR_MODE=google` and valid `GOOGLE_CREDENTIALS_PATH` + `GOOGLE_TOKEN_PATH` exist.
