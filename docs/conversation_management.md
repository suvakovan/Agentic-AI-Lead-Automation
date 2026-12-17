# Conversation Management & Warm Requalification (Phase 8)

## 1. Reply Classification (`app/conversations/reply_handler.py`)

`classify_reply()` distinguishes:
- `OPT_OUT`, `HUMAN_ASSISTANCE`, `COMPLAINT`
- `CANCEL_MEETING`, `RESCHEDULE_MEETING`, `REJECT_MEETING`, `PREFERRED_TIME`
- `QUALIFICATION_UPDATE`, `UNCLEAR`

When `pending_response_type` is `PREFERRED_TIME` or `ALTERNATIVE_SLOT`, expressions such as `"Tomorrow at 3 PM IST"` are routed to booking without overwriting the project's implementation timeline.

## 2. Warm Lead Requalification

```mermaid
flowchart LR
    A[Warm Lead: Need a website] --> B[Send warm_followup + Schedule 24h Reminder]
    B --> C[Customer Reply: INR 100000 in 15 days]
    C --> D[Cancel Pending Reminder]
    D --> E[Requalify & Rescore -> Hot]
    E --> F[Send meeting_invitation]
```
