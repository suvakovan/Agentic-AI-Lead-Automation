# Phase 3 webhook architecture

These endpoints simulate Instagram and website inputs on localhost. There is no Meta connection, provider authentication, translation, new inference, graph execution or external delivery. Use synthetic data and keep `RELAY_MODE=replay`.

## Request flow

```mermaid
flowchart TD
    IG[Instagram POST] --> V[Validate source envelope]
    WEB[Website POST] --> V
    V -->|invalid| Bad[422 with correlation ID]
    V -->|valid| N[Registered adapter creates Lead]
    N --> T[BEGIN IMMEDIATE]
    T --> K{Source and event ID known?}
    K -->|same fingerprint| R[Return original event snapshot]
    K -->|different fingerprint| C[Roll back and return 409]
    K -->|new| I[Resolve email, phone and handle]
    I --> A[Capture event and redacted activity]
    A --> G{Conflict or protected status?}
    G -->|yes| H[Review or suppress as appropriate]
    G -->|no| E[Existing qualification and routing]
    H --> S[Save receipt and commit]
    E --> S
    R --> OK[200 with correlation ID]
    S --> OK
    T -->|storage failure| F[Roll back and retry transient failures]
    F -->|exhausted| Q[Record safe fallback and return 503]
```

## Ownership

1. FastAPI middleware assigns a new server-generated UUID for every request. The UUID appears in the response header and structured request log. The first successful capture also records it in the activity history. Client-supplied trace headers are ignored.
2. `app/schemas/intake.py` validates each source. `app/adapters.py` uses type dispatch to implement a common `normalize(envelope) -> Lead` interface. Existing imports through `app.schema` remain available.
3. `app/api/webhooks.py` calls `Engine.ingest` once. The engine normalizes before taking the SQLite write reservation. The existing repository handles duplicate checks, aliases, event history, snapshots and the simulated outbox. No route executes SQL.
4. `events.result.submission` holds explicitly supplied answers, the interaction type and permitted metadata in the existing result JSON. The original message is transient. Normalized text enters the existing workflow. The CRM profile and its extracted facts retain the existing semantics.
5. The successful response describes the persisted event snapshot. The API exposes the original CRM source separately as `lead_source`. A matched identity is a new interaction. An exact replay returns the recorded snapshot without running qualification, sending a message or appending another capture.

A future source needs a strict input model, a registered adapter, an HTTP contract and an extension to the source values accepted by the SQLite schema. Those changes do not require a second lead-processing workflow. The canonical lead is the in-memory handoff point for future orchestration.

## Failure handling

- Invalid requests fail before write attempts. Unknown field names, raw inputs and exception messages are excluded from validation errors.
- SHA-256 of source plus a colon and the external event ID identifies an event. A versioned SHA-256 fingerprint covers the validated source envelope, including structured answers and metadata. The receipt time and correlation ID are excluded. Validated equivalent contact formatting and UTC-equivalent timestamps can therefore replay safely.
- Phase 2 fingerprints remain readable for legacy payloads without added answers or metadata. Legacy receipts can have a null submission. No schema migration is needed.
- The event primary key and write transaction serialize duplicate submissions. Identity disputes do not merge profiles. The existing policy routes them to review while honoring opt-outs and terminal states. A changed event under the same ID returns 409.
- Storage errors roll back. Operational failures retry up to the configured total attempt limit. If exhausted, the database sidecar records a sanitized error and correlation ID when writable. Retry the original request after recovery.
- An unexpected processing exception rolls back the business writes. The service attempts to add a separate, sanitized ingestion incident to the error queue and returns 500. If the incident cannot be stored, the request log still carries the trace ID.

See [normalization](data_normalization.md), [request examples](payload_examples.md) and the [CRM architecture](database_architecture.md).
