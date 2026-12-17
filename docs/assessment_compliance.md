# Assessment compliance

Status describes the evidence available for this local submission. COMPLETE means the stated scope was verified. PARTIAL means the underlying path exists with a material gap. UNVERIFIED means execution evidence is absent. MISSING means the path does not exist. No employer score is estimated.

## Section 4 mandatory requirements

| Requirement | Status | Implementation and evidence | Demonstration and remaining work |
|---|---|---|---|
| 4.1 Two sources and canonical schema | COMPLETE | app/adapters.py, app/schema.py, tests/test_webhooks.py | Submit Website and Instagram in Lead Simulator. The same normalized email links both. |
| 4.1 Structured LLM facts, validation, retry and repair | PARTIAL | app/extract.py, app/llm, tests/test_nim_qualification.py, tests/test_groq_provider.py, tests/test_phase4.py | Show qualification fields and mocked repair tests. Successful fresh live inference remains unverified. |
| 4.1 Persistent lead and activity fields | COMPLETE | app/database, tests/test_crm.py, tests/test_langgraph.py | Open CRM record, score breakdown, owner and history. |
| 4.1 Valid status transitions enforced in code | COMPLETE | app/database/repository.py, app/policies/review_transitions.py, tests/test_crm.py | Inspect the persisted progression and invalid-transition tests. |
| 4.1 Score, explanation, confidence and rubric | COMPLETE | app/scoring, config/scoring_rubric_v1.json, tests/test_scoring.py | Inspect score breakdown and rubric version. Benchmark Hot recall remains 63.2%. |
| 4.1 Hot consultation, Warm follow-up, Cold park, review | PARTIAL | app/policy.py, app/actions, app/scheduling, tests/test_phase8.py, tests/test_final_audit.py | Booking, messaging and review work locally. A real Google Meet conference and delivery to a test recipient remain unverified. Teams has no adapter. |
| 4.1 Clarification and conservative no-reply scoring | COMPLETE | app/agents/qualification.py, app/scoring/explanation.py, tests/test_scoring.py | Warm lead preserves null budget and timeline and asks up to two questions. Conversation qualification corrections currently re-enter through the source. |
| 4.2 Cross-channel identity | COMPLETE | app/database/repository.py, tests/test_webhooks.py, demo_verification.json | Exact normalized email/phone matches one lead. Conflicting identifiers are held for review. |
| 4.2 Webhook idempotency | COMPLETE | app/workflows, app/database/repository.py, tests/test_crm.py, tests/test_langgraph.py | Replay returns original receipt, altered payload returns 409. Final benchmark duplicate cases passed 5/5. |
| 4.2 Failure handling | PARTIAL | app/extract.py, app/reliability, app/engine.py, tests/test_phase7.py, tests/test_phase8.py | Isolated fault checks passed 7/7. External provider reconciliation and delivery crash recovery remain unverified. |
| 4.2 Rate limits and opt-out | COMPLETE | app/guardrails/action_policy.py, tests/test_phase7.py, tests/test_final_audit.py, tests/test_meta_whatsapp.py | Standard outreach is capped at three messages. Up to three transactional booking replies share a combined ceiling of six. Consent is checked on both paths. |
| 4.2 Audit history | COMPLETE | app/engine.py, app/workflows, tests/test_qualification_audit.py | Trace sanitized input reference, validated output, action and prompt/model metadata. |
| 4.3 Prompt injection resistance | COMPLETE for tested cases | app/guardrails, app/agents/evidence.py, tests/test_phase7.py | Injection example remains Cold, opens review and sends nothing. This benchmark covers a finite set of probes. |
| 4.3 No fabricated prices or commitments | COMPLETE for tested templates | app/policy.py, app/messaging/template_manager.py, templates, tests/test_phase8.py | Show the approved template and the explicit simulated meeting label. |
| 4.3 Responsible personal data | PARTIAL | app/utils/logging.py, app/guardrails/privacy.py, docs/security_audit.md | Local synthetic records, masking and opt-out verified. Production retention, access controls and real-data review remain open. |
| 4.3 Immediate sensitive escalation | COMPLETE for tested cases | app/guardrails, app/services/intake_projection.py, tests/test_phase7.py, tests/test_final_audit.py | Submit abuse, a complaint or a human request. Inspect the pending ticket and paused trace. |
| 4.3 Secrets from environment | COMPLETE | app/config.py, .env.example, .gitignore, security_scan.json | Environment examples, staged files and the initial README-only commit were checked before publication. |

## Employer scoring categories

| Category | Marks available | Status | Evidence and correction |
|---|---:|---|---|
| Workflow and agent design | 15 | COMPLETE | Architecture and six workflow diagrams, SQLite interrupt/restart tests, actual workflow traces. |
| Qualification and scoring | 20 | PARTIAL | Deterministic rubric and evidence validation work. Benchmark missed 7 of 19 Hot cases. Validate fresh provider outputs and review multilingual funding and multi-service ambiguity. |
| Evaluation rigor | 20 | PARTIAL | 50 separated scenarios, confusion matrix, extraction/routing/safety metrics and frozen prompt comparison. Independently adjudicate labels and run paired live evaluation with approved budget. |
| CRM, routing and reliability | 15 | PARTIAL | Transactional CRM, 5/5 duplicate scenarios and 7/7 fault probes. Verify real booking and external provider crash behavior. |
| Guardrails and compliance | 10 | PARTIAL | Local privacy, consent and injection evidence. Production authentication, retention and Git-history inspection remain open. |
| Product thinking | 10 | COMPLETE | Mini PRD, explicit product boundaries, measurable proposed goals, human review and reflection. |
| Code, documentation and demo | 10 | PARTIAL | Public repository, setup instructions, tests, screenshots and demo script. The recorded video remains pending. |
| Bonus opportunities | Up to 10 | PARTIAL | Dashboard, workflow traces, multilingual inputs and stored feedback exist. Real Meta/Calendar/SMTP/n8n execution has limited or unverified evidence. Feedback does not automatically retrain scoring. |

Evidence index is in [test report](test_report.md), [evaluation](evaluation_report.md), [demo inputs](demo_inputs.md) and [submission checklist](submission_checklist.md).
