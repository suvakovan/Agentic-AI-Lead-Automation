# Relay AI final submission report

**Candidate:** Suvakovan S · **Assessment:** Prewise Digital, AI Engineer (AI Workflows)

## Readiness

| Category | Status | Evidence |
|---|---|---|
| Local application and synthetic demo | READY | 180 backend tests and 88 subtests, five component tests, browser workflow, stored CRM and simulated booking |
| Mandatory Section 4 | PARTIALLY READY | Offline qualification and routing verified. Fresh live LLM and Google Meet execution remain open. |
| Offline and replay evaluation | READY | Full 50-scenario benchmark, scoring and safety runs, frozen comparison, charts and failure analysis |
| Qualification quality | PARTIALLY READY | 84% classification, 63.2% Hot recall and 78% routing. Quality targets remain unmet. |
| Live integrations | UNVERIFIED | Optional providers and transport code exist. No fresh verified live LLM/Calendar/SMTP/Meta/n8n end-to-end result in this audit. |
| Documentation and local artifacts | READY | README, diagrams, rubrics, PRD, reflection, disclosure, demo and interviews |
| Public code repository | READY | Source, README, synthetic datasets, tests and assessment artifacts are available on the public GitHub repository. |
| Video and form submission | PENDING | The script and submission checklist are ready. Recording and form submission remain candidate actions. |

## Fixes and evidence

The capture transaction now projects conversation and review records without duplicating delivery. Reply receipts use idempotency fingerprints. Booking rejects opt-out and mismatched reference ownership, and missing resources return 404. Live booking with no confirmed video link preserves a pending or failed outcome. Reply screening blocks injection before the time parser. Standard and transactional messages have durable budgets. Vite now serves direct dashboard navigation without routing HTML to the API. The launcher keeps staff tokens out of its output.

Evaluation now uses correct classifications in the accuracy numerator and distinguishes progressive qualification actions from repeated message kinds. Isolated tests no longer overwrite public results. The benchmark completed all 50 scenarios. The observed failures concern qualification and routing quality, including a multi-service Hot case that pauses for review. See [evaluation evidence](evaluation_report.md) and [test commands and outcomes](test_report.md).

## Files and artifacts

| Group | Files |
|---|---|
| New app and regression code | app/services/intake_projection.py, tests/test_final_audit.py |
| New local verification scripts | scripts/verify_submission.py, scripts/audit_secrets.py, frontend/scripts/audit-browser.cjs |
| Modified backend | app/engine.py, app/api/actions.py, app/database/repository.py, app/actions/action_router.py, app/conversations/conversation_state.py, app/conversations/reply_handler.py, app/guardrails/action_policy.py, app/messaging/delivery_service.py, app/reliability/rate_limiter.py, app/scheduling/booking_service.py, config/guardrail_policy.json, start.py, relay_check.py |
| Modified frontend | frontend/vite.config.ts, frontend/.env.example, frontend/src/pages/LeadSimulator.tsx, frontend/src/pages/Conversations.tsx, frontend/src/pages/LeadDetails.tsx |
| Modified evaluation and tests | evaluation/report.py, evaluation/runner.py, tests/test_phase10_evaluation.py, tests/test_phase7.py, tests/test_relay_check.py, tests/test_scoring.py |
| New reports | assessment_compliance.md, architecture.md, workflow.md, mini_prd.md, reflection.md, ai_assistance.md, test_report.md, security_audit.md, github_preparation.md, demo_inputs.md, demo_script.md, interview_preparation.md, submission_checklist.md, submission_report.md |
| New proof artifacts | browser_verification.json, demo_verification.json, security_scan.json, screenshots/README.md and 14 PNGs, scoring_rubric.pdf (1 A4 page), mini_prd.pdf (2 A4 pages) |
| Updated documents | README.md, .gitignore, prompts/README.md, evaluation_report.md, scoring_rubric.md, communication_policy.md, google_calendar_setup.md, database_architecture.md, database_schema.md |
| Generated evaluation | evaluation/results/latest_summary.json and per-run JSON, CSV and charts. Refreshed qualification, scoring and guardrail reports in evaluation/reports. |

Exact setup, startup and evaluation commands are in [README](../README.md). The published source and review steps are in [GitHub preparation](github_preparation.md). The 4:30 narration, mock data and video capture checks are in [demo script](demo_script.md). The [checklist](submission_checklist.md) records open external actions.

The local audit preceded publication to the existing public GitHub repository. The demo recording and submission form remain pending.
