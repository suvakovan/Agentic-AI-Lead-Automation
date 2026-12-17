# Guardrails Architecture (Phase 7)

## 1. Layered Enforcement

Relay AI enforces security and safety deterministically outside the LLM (`config/guardrail_policy.json`, `app/guardrails/`):

1. **Input Validation (`input_validator.py`):** Rejects empty/oversized payloads (`> 4000` chars or `> 65536` bytes), strips HTML, normalizes Unicode (NFC/NFKC) while preserving Tamil/Hindi/Tanglish/Hinglish, and blocks customer-supplied internal fields (`lead_score`, `classification`, `confidence`, `system_prompt`, `owner`, `internal_status`, `approval_status`, `execution_permissions`, `allowed_actions`).
2. **Prompt-Injection Screening (`injection_detector.py`):** Detects rule-override attempts, score-manipulation prompts, and instruction-leak probes without false-positiving on legitimate terms like `"automation"` or `"CRM system"`.
3. **Sensitive Content & Consent (`sensitive_content.py`, `consent_manager.py`):** Detects opt-outs, complaints, legal threats, human-agent requests, refunds, privacy requests, and disclosed credentials.
4. **Output & Evidence Validation (`output_validator.py`, `evidence_validator.py`):** Validates model JSON against strict Pydantic schemas (`Facts`, `Qualification`) and rejects ungrounded budget, timeline, or authority claims.
5. **Risk Engine (`risk_engine.py`):** Assigns `LOW`, `MEDIUM`, `HIGH`, or `CRITICAL` independently of commercial lead score.
6. **Action Authorization (`action_policy.py`):** Every outbound action must pass `authorize_action()` before queueing or delivery.

## 2. Guardrail Execution Flow

```mermaid
flowchart TD
    A[Incoming Webhook] --> B[Size & Internal-Field Check]
    B --> C[Unicode Normalization & Input Validation]
    C --> D[Consent & Opt-Out Check]
    D --> E[Sensitive & Injection Screening]
    E -->|CRITICAL / HIGH| F[Suppress or Route to Human Review]
    E -->|Normal| G[AI Qualification]
    G --> H[Schema & Evidence Validation]
    H --> I[Deterministic Scoring]
    I --> J[Action Authorization Policy]
    J -->|Allowed| K[Simulated Outbox Delivery]
    J -->|Blocked| L[Audit & Suppress / Review]
```
