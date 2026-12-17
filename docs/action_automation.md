# Action Automation Architecture (Phase 8)

## 1. Action Routing Strategy (`app/actions/action_router.py`)

`ActionRouter` executes the ACT stage deterministically using Phase 6 scoring and Phase 7 authorization (`authorize_action()`):
- **Hot (`invite`):** Cancels pending follow-up reminders, sends `meeting_invitation`, and transitions conversation to `AWAITING_SLOT`.
- **Warm (`follow_up`):** Sends `warm_followup` with up to 2 clarification questions and schedules a single 24-hour reminder (`scheduled_actions`).
- **Cold (`park`):** Parks the lead with commercial reason; zero unnecessary outreach.
- **Low Confidence / Sensitive (`review`):** Escalates via `escalate_to_human()`, pauses automation, and cancels pending reminders.
- **Opted Out (`opt_out`):** Immediately revokes consent, cancels pending outbox and scheduled reminders, and suppresses all outreach.

## 2. Hot Lead Booking Journey

```mermaid
flowchart LR
    A[Hot Lead] --> B[authorize_action]
    B --> C[Send meeting_invitation]
    C --> D[Customer Reply: Tomorrow at 3 PM IST]
    D --> E[Availability & Conflict Check]
    E -->|Available| F[Create SIM-MEETING + Send Confirmation]
    E -->|Conflict| G[Offer up to 3 Verified Alternatives]
```
