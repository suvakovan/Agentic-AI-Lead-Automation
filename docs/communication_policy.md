# Communication Policy & Consent Enforcement (Phase 7)

## 1. Durable Communication Caps (`app/reliability/rate_limiter.py`)

- **Standard automation:** Up to `3` non-cancelled outbound records per lead across the outbox and conversation ledger. An outbox receipt mirrored into a conversation counts once.
- **Booking replies:** Up to `3` additional acknowledgements and alternatives in response to explicit booking actions. The combined limit is `6`. Consent and protected CRM status checks apply to both budgets.
- **Marketing follow-up cooldown:** Maximum `1` `follow_up` message per 24 hours.
- **Clarification questions:** Maximum `2` questions per message.
- **Duplicate template prevention:** `UNIQUE(lead, kind)` enforces at most one `follow_up`, one `invite`, and one `acknowledge` per lead.

## 2. Consent Enforcement Flow

```mermaid
flowchart TD
    A[Outbound Action Requested] --> B[consent_manager.is_opted_out]
    B -->|Opted out| C[Block & Audit CUSTOMER_OPTED_OUT]
    B -->|Active| D[action_policy.authorize_action]
    D -->|Protected Status / Rate Limit| E[Block & Route to Review]
    D -->|Authorized| F[Queue Outbox & Deliver]
```

- An opt-out (`Stop messaging me`, `Do not contact me`, multilingual equivalents, or `POST /api/v1/leads/{lead_id}/opt-out`) immediately sets `opted_out=1`, moves the lead to `Opted out`, cancels any `pending` outbox rows, and suppresses all future automated sends—even on Warm-to-Hot progression or workflow resumption.
