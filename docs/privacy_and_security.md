# Privacy, PII Protection & Secret Management (Phase 7)

## 1. Personal Information Masking (`app/guardrails/privacy.py`)

- **Email:** `a***@example.test` (`mask_email`)
- **Phone:** `+91******1234` (`mask_phone`)
- **Username:** `r***r` (`mask_username`)
- **Credentials & Secrets:** `api_key`, `token`, `secret`, `password`, `authorization` fields and patterns (`nvapi-`, `gsk_`, `sk-`, `Bearer ...`) are replaced with `[redacted]` / `[redacted credential]`.

## 2. Storage & Logging Boundaries

- Canonical contact details are stored only in SQLite `leads` and `aliases` for legitimate CRM resolution.
- Contact identifiers are redacted before LLM inference (`app/workflows/nodes.py:material`).
- Audit logs, guardrail events, validation error responses, and LangGraph checkpoints exclude raw customer text, secrets, and hidden model reasoning.
- **Compliance Note:** This prototype uses synthetic data on localhost and does not claim formal GDPR/DPDP legal compliance without external audit.

## 3. Secret Management

- Credentials (`NVIDIA_API_KEY`, `GROQ_API_KEY`, `RELAY_API_KEY`, `WORKFLOW_REVIEWER_TOKEN`) are loaded strictly from environment variables / `.env` (excluded via `.gitignore`).
- `.env.example` contains empty placeholders only.
- Protected `/api/v1/guardrails/*`, `/api/v1/reliability/*`, `/api/v1/errors*`, `/api/v1/leads/*/consent`, `/api/v1/leads/*/opt-out`, `/api/v1/workflows/*`, and `/api/v1/leads/*/rescore` require `Authorization: Bearer <WORKFLOW_REVIEWER_TOKEN>`.
