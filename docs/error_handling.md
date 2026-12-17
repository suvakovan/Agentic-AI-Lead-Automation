# Error Handling & Dead-Letter Queue (Phase 7)

## 1. Persistent Error Queue (`app/reliability/error_queue.py`)

- **CRM-backed `errors` table:** Captures `llm`, `delivery`, and `ingestion` failures with sanitized reason codes, attempt counts, and `resolved` status.
- **Fallback `.queue` JSONL file:** When SQLite itself is unavailable, `Engine.transact()` writes a sanitized failure record (event hash, correlation ID, error class) to `<DATABASE_PATH>.queue` with `fsync`.

```mermaid
flowchart LR
    A[LLM / Delivery / CRM Failure] --> B{SQLite Available?}
    B -->|Yes| C[Insert into errors table + Route to Review]
    B -->|No| D[Append sanitized entry to .queue + HTTP 503]
    C --> E[Staff GET /api/v1/errors]
    E --> F[POST /api/v1/errors/id/retry or resolve]
```

## 2. Recovery Operations

- Staff endpoints (`GET /api/v1/errors`, `POST /api/v1/errors/{error_id}/retry`, `POST /api/v1/errors/{error_id}/resolve`) require `Authorization: Bearer <WORKFLOW_REVIEWER_TOKEN>`.
- Events rejected with `503` (CRM offline) must be replayed from the source webhook using the same `submission_id` or `mid`.
