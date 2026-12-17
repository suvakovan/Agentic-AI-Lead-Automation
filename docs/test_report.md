# Final verification report

Windows PowerShell, Python 3.12.10, SQLite, Node.js 24.14.0, npm 11.9.0 and Microsoft Edge through Playwright. Database tests use temporary files. The browser demo uses a separate ignored CRM and an isolated local token.

## Installation and automated checks

| Check | Command or environment | Observed result |
|---|---|---|
| Clean Python installation | A new venv created with Python 3.12.10, then python -m pip install -r requirements.txt -r requirements-eval.txt | Installed from manifests in the isolated venv. Network access required an approved run. |
| Consistency | python -m pip check in the clean venv | No broken requirements found. |
| Earlier clean backend snapshot | python -m pytest -q --tb=short -p no:cacheprovider | 145 passed and 84 subtests passed in 201.98 s before the later Meta, Groq and n8n additions were included. |
| Focused final safety/booking suite | python -m pytest -q --tb=short -p no:cacheprovider tests/test_final_audit.py tests/test_meta_whatsapp.py tests/test_phase8.py tests/test_phase7.py | 22 passed and 7 subtests passed in 53.28 s after the reply guard, message-cap and provider confirmation corrections. |
| Expanded backend regression before diagnostic fixture correction | python -m pytest -q --tb=short -p no:cacheprovider | 179 passed, one failed HTTP-status subtest and 87 passed subtests in 457.17 s. The Windows loopback diagnostic fix was verified separately. |
| Expanded backend regression | LLM_MODE=offline, then python -m pytest -v --tb=short -o faulthandler_timeout=45 -p no:cacheprovider in the clean venv | 180 passed, 88 subtests passed, zero failures/skips in 490.22 s. The suite loaded before the final diagnostic source edit. The next row covers that edit directly. |
| Final diagnostic regression | python -m pytest -q --tb=short -p no:cacheprovider tests/test_relay_check.py | 3 passed and 5 subtests passed in 2.32 s, including the synthetic 401 and redirect rejection. |
| Clean frontend installation | npm.cmd ci --no-audit --no-fund in a fresh source copy | 470 packages installed in 58 s. |
| Clean frontend build and tests | npm.cmd run build and npm.cmd test in the clean copy | Build passed in 72 s. Four component tests passed in 15.88 s on that snapshot. |
| Current frontend build and tests | npm.cmd run build and npm.cmd test | TypeScript and Vite production build passed in 64 s. Five component tests passed in 34.99 s. |
| Lint | Package scripts inspected | No lint script is defined. |
| Section 4 payload verification | python -m scripts.verify_submission | Seven exact synthetic messages, seven replays and conflicts, one cross-channel match and /health, /docs and /redoc verified. |
| Offline assessment benchmark | python -m evaluation.run --mode offline | 50 scenarios, classification/routing/extraction findings in the generated report. All 7 fault probes passed. |
| Qualification comparison | python -m evaluation.runners.qualification_evaluator --stage final | Development, holdout, challenge, failure probes and both historical replay variants ran. |
| Scoring and safety suites | python -m evaluation.runners.scoring_evaluator and python -m evaluation.runners.phase7_evaluator | Both completed and wrote reports in evaluation/reports. |
| Standalone fault and safety probes | python -m evaluation.run --suite reliability and python -m evaluation.run --suite safety | 7/7 reliability checks. Safety detected 3/3 injections and 3/3 sensitive cases, and enforced 1/1 opt-out. |
| Optional n8n branch logic | node relay-n8n/tests/check-branches.cjs | All seven receipt routes passed locally. Live n8n execution remains unverified. |

The initial sandboxed Vite build failed on esbuild directory access. The approved local build passed and emitted a bundle-size warning. npm also reported an existing Recharts deprecation notice. An early clean Python run exposed a timing-sensitive circuit-breaker test. The test now advances a controlled monotonic clock. New regression tests initially exposed a Windows SQLite handle cleanup issue and a report assertion racing a concurrent run. Both tests now isolate their resources. The booking suite caught a conflict between an initial combined message cap and expected customer-triggered acknowledgements. The policy now reserves three bounded booking replies while sharing consent and status enforcement.

## Browser verification

Node ran frontend/scripts/audit-browser.cjs against Vite on 5174 and FastAPI on 8001. Nine preset submissions and one single-service booking lead used the real loopback webhook routes. The browser checked one matching cross-channel identity, an opt-out outcome, Cold parking, review and Warm follow-up. It waited for 13 dashboard views to load, exercised View Conversation and Send, and verified a rendered SIMULATED_CONFIRMED meeting with no external meeting URL. Page errors observed were zero. The 390 × 844 overview had no horizontal overflow. The desktop viewport was 1440 × 1000. [Browser evidence](browser_verification.json) · [Screenshots](screenshots/README.md)

Relative links were checked across 60 Markdown files and no missing targets were found. Headless Edge rendered the scoring rubric at one A4 page and the mini PRD at two. Successful fresh LLM inference, real Meta delivery, SMTP, Google Meet creation, n8n execution and published GitHub/video remain unverified. See [compliance](assessment_compliance.md) and [security](security_audit.md).
