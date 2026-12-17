# Message Delivery & Templates (Phase 8)

## 1. Approved Templates (`templates/*.txt`)

- `meeting_invitation.txt`, `meeting_confirmation.txt`, `meeting_reschedule.txt`, `meeting_cancellation.txt`, `warm_followup.txt`, `clarification.txt`, `nurture.txt`, `slot_alternatives.txt`, `handover.txt`.
- `render_template()` validates all required placeholders, rejects `{` / `}` inside variable values, and blocks unsupported price/guarantee/link claims.

## 2. Delivery Lifecycle & Failure Recovery

```mermaid
flowchart LR
    A[DeliveryService.send_templated] --> B{Idempotency Key Exists?}
    B -->|Yes| C[Return Existing Message]
    B -->|No| D[authorize_action]
    D -->|Blocked| E[Audit & Suppress]
    D -->|Allowed| F[Simulation / SMTP Provider]
    F -->|Success| G[Persist messages + Audit]
    F -->|Failure| H[Queue errors + Route to Review]
```
