# Reliability & Fault Tolerance (Phase 7)

## 1. Retry & Circuit Breaker (`config/reliability_policy.json`)

- **Retry Policy (`app/reliability/retry_policy.py`):** Up to 3 total attempts, exponential backoff (`0.25s` base, `4.0s` max) with jitter (`0.2`), and `Retry-After` support. Non-retryable errors (`missing_credentials`, `authentication_failed`, `unsupported_request`, `invalid_payload`, `opt_out`) fail fast.
- **Circuit Breaker (`app/reliability/circuit_breaker.py`):** Per-provider `CLOSED -> OPEN -> HALF_OPEN` state machine (5 consecutive failures -> 60s recovery period -> 1 probe).

```mermaid
stateDiagram-v2
    [*] --> CLOSED
    CLOSED --> OPEN: 5 consecutive transient failures
    OPEN --> HALF_OPEN: 60s recovery timeout elapsed
    HALF_OPEN --> CLOSED: Probe succeeds
    HALF_OPEN --> OPEN: Probe fails
```

## 2. Transactional Idempotency & Restart Recovery

- Webhook intake reserves `(event, fingerprint)` atomically in SQLite (`BEGIN IMMEDIATE`).
- Replaying an identical event returns the persisted CRM receipt without re-invoking the LLM or duplicating outbox messages.
- Outbox rows use `UNIQUE(lead, kind)` to prevent duplicate follow-ups or invitations across restarts.
