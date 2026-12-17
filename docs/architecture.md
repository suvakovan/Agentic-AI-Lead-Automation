# Relay AI architecture

Relay AI is a local assessment application for synthetic technology-services enquiries. React renders persisted FastAPI data. The Python engine runs a compiled LangGraph, validates qualification facts, applies deterministic scoring and commits CRM decisions to SQLite. It is not a deployed sales service.

## Components and choices

| Component | Actual implementation | Why it fits this assessment |
|---|---|---|
| React, TypeScript, Vite | frontend/src/App.tsx; frontend/src/api | Typed interactive CRM, inspection and simulator screens; a separate local API |
| FastAPI, Pydantic | app/main.py; app/api; app/schemas | Request contracts, sanitized failures and generated Swagger |
| Source adapters | app/adapters.py; app/schemas/intake.py | Instagram and website payloads share a canonical Lead |
| LangGraph | app/workflows/lead_graph.py | Conditional branches, explicit state, persistent interrupts and restart recovery |
| Qualification | app/extract.py; app/agents; app/llm | One extraction boundary with offline, replay and live-provider modes |
| Evidence validation | app/agents/evidence.py; app/guardrails | Reject unsupported facts rather than accepting schema validity alone |
| Scoring | app/scoring; config/scoring_rubric_v1.json | Reproducible weights, explanations, policy hash and separate confidence |
| SQLite | app/database/connection.py; repository.py | Portable local persistence, WAL, foreign keys and forward migrations through schema version 7 |
| Actions | app/actions; app/messaging; app/scheduling | Bounded deterministic communication and simulated calendar operations |
| Human supervision | app/services/handover_service.py; review_service.py | Persistent tickets, optimistic versions, decisions and feedback |
| Evaluation | evaluation/runner.py; metrics; datasets | Isolated scenario execution with labels outside application inputs |
| Observability | app/utils/logging.py; audit table; workflow checkpoint store | Correlation IDs, sanitized failures, decision history and node traces |

## Execution and persistence

The API validates a payload before the adapter normalizes it. The graph checks the source-scoped event receipt, resolves identities, screens risk, extracts and validates facts, prepares clarification, then scores and selects a route. The committing transaction rechecks identity, consent and idempotency. It stores the lead, activity, score history, event result and simulated outbox receipt together.

The final audit added app/services/intake_projection.py to mirror those committed receipts into the existing conversation UI and create pending handover tickets. This projection never sends a second message. It runs in the same CRM transaction. New tickets remain pending for explicit assignment; the assignment service is separately available.

LangGraph checkpoints use a separate SQLite database next to the CRM. CRM receipts are authoritative after a crash between the CRM commit and checkpoint update. Workflow input/state avoids raw contact data where possible. A review interrupt persists until an authorized reviewer records a decision; review approval does not imply an external message was sent.

Conversation replies use their event ID and content fingerprint in the audit table. Exact replies replay their saved outcome; changed payloads conflict. Booking requests have unique references and check consent. Simulated meeting references are not Google Meet links. Qualification corrections should currently be submitted through a source webhook with the same identity; the conversation service can classify a reply as REQUALIFY_AT_SOURCE without automatically re-running extraction.

## AI versus application authority

The live model only proposes structured facts. It cannot select an owner, issue SQL, assign a score, contact customers or book a meeting. Pydantic schemas, evidence rules, scoring, opt-out, status transitions and action authorization are enforced in Python. Clarifications and customer messages use deterministic templates, not additional LLM calls.

Offline mode uses evidence and rule extraction. Replay uses authored historical fixtures. The live provider factory supports NVIDIA, Groq and an HTTPX adapter. Successful fresh inference and a paired live prompt comparison remain unverified. The optional Meta and n8n transports are described in their separate guides.

## Reliability boundaries

SQLite uses BEGIN IMMEDIATE, parameterized queries, foreign keys and WAL. Migrations are forward-only and must not reset a database. Error records fall back to a sanitized sidecar queue when the CRM is unavailable. LLM retry/repair budgets and circuit-breaker behavior are bounded.

Local simulation is transactionally testable. SMTP/calendar adapters are present but have not been verified against external services. External side effects inside a database transaction cannot promise exactly-once delivery after a process crash; a production deployment needs a durable delivery worker, reconciliation and provider-supported idempotency.

## Security and scaling

The API accepts loopback clients only. Staff functions use a shared local bearer token. Caller-supplied role headers are demonstration roles, not production identity-based RBAC. Browser token storage is localStorage; use only this synthetic local environment and clear it after demonstration.

For production, add authenticated principals, server-assigned roles, TLS, retention controls, webhook signature verification and rate limiting at the edge. Migrate repositories and migrations to PostgreSQL, replace SQLite-specific SQL/locks, introduce a durable queue and a supported distributed checkpoint store. This is a proposed migration, not an implemented deployment.

See [workflow diagrams](workflow.md), [database schema](database_schema.md), [security audit](security_audit.md) and [test evidence](test_report.md).
