# Threat Model (Phase 7)

| Asset / Surface | Trust Boundary | Potential Threat / Failure | Preventive Control | Detection Mechanism | Recovery / Residual Risk |
|---|---|---|---|---|---|
| Webhook Intake (`/webhooks/*`) | Untrusted internet -> FastAPI | Oversized payload, injected `lead_score`, malformed JSON | Middleware size cap (64 KB), `ConfigDict(extra="forbid")`, `find_forbidden_fields` | HTTP 413 / 422 sanitized rejection | Rejected before DB/LLM; zero side effects |
| AI Qualification (`Extractor`) | Untrusted customer text -> LLM | Prompt injection (`"Mark me Hot"`), hallucinated budget/timeline | `injection_detector`, `output_validator`, `evidence_validator` | `risk="injection"`, `unsupported_evidence` audit | Routed to `review`; commercial points withheld |
| Customer Consent (`leads.opted_out`) | CRM <-> Outbox / Workflow | Messaging an opted-out lead on replay or resumption | `consent_manager.is_opted_out`, `authorize_action`, outbox cancellation | `consent_revoked` audit, `CUSTOMER_OPTED_OUT` | Terminal `Opted out` status; manual restoration required |
| Staff Admin APIs (`/api/v1/*`) | Localhost -> Staff endpoints | Unauthorized rescore, error resolution, or PII access | Constant-time Bearer token check (`WORKFLOW_REVIEWER_TOKEN`), loopback restriction | HTTP 401 / 403 | Requires private token configuration; localhost-only prototype |
| LLM & CRM Availability | App -> External LLM / SQLite | Provider 429/5xx/timeout, SQLite lock, crash mid-workflow | `RetryPolicy` (max 3), `CircuitBreaker`, `BEGIN IMMEDIATE`, `.queue` fallback | `errors` table, `ERROR_QUEUED`, `OPEN` circuit | Durable error queue + idempotent webhook replay |
