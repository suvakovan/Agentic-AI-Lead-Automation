# Relay AI

**Agentic Lead Automation and Sales Intelligence Platform**

Suvakovan S · Prewise Digital AI Engineer (AI Workflows) assessment

**Live Demo:** [https://relay-ai-production-c0abff27.up.railway.app/](https://relay-ai-production-c0abff27.up.railway.app/) *(use synthetic contacts and enter a distinct email or phone for each standalone scenario test in Lead Simulator)*

[Watch the demo video on Google Drive](https://drive.google.com/file/d/1pmubMLbaWnZwQyehvMTiXtxuTxtIU05d/view?usp=sharing)

## Quick start

Use Git, Python 3.12 and Node.js 24 with npm. Clone the public repository in Windows PowerShell. If you already have the source, start at the virtual environment step from the repository root.

~~~powershell
git clone https://github.com/suvakovan/Agentic-AI-Lead-Automation.git
Set-Location Agentic-AI-Lead-Automation
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt -r requirements-eval.txt
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
Push-Location frontend
npm.cmd ci
Pop-Location

$env:LLM_MODE = 'offline'
$env:DELIVERY_MODE = 'simulation'
$env:CALENDAR_MODE = 'simulation'
$env:ALLOW_EXTERNAL_SENDS = 'false'
$env:WHATSAPP_ENABLED = 'false'
.\.venv\Scripts\python.exe start.py --database assessment-demo.db --seed --open-browser
~~~

Open the [dashboard](http://127.0.0.1:5173) and [Swagger](http://127.0.0.1:8000/docs). Use Lead Simulator for synthetic enquiries. **Always enter a distinct email (or phone/username) when testing a new standalone scenario** (`Hot`, `Warm`, `Cold`, `Adversarial`, `Opt-out`, `Ambiguous`); reusing an existing email resolves to that CRM lead and merges previously confirmed facts instead of scoring the new message from scratch. For Workflow, Meetings, Human Review and Evaluation, set a private `WORKFLOW_REVIEWER_TOKEN` in the ignored `.env`, restart and enter the same value in Settings. The launcher keeps the token out of terminal output. If `py` is unavailable, use a verified Python 3.12 executable with `-m venv .venv`.

## Project overview

Relay AI captures enquiries, extracts structured facts, updates a local CRM, prioritizes leads and coordinates sales actions with human supervision. The assessment demo runs offline with synthetic data and simulated delivery.

## Business problem

Small technology-services teams receive messages across channels. Manual qualification can delay responses, duplicate records and obscure buyers with funded, urgent projects.

## Solution

One canonical intake contract feeds a checkpointed workflow. Confirmed facts and identities persist across interactions. A configurable rubric determines the commercial tier, while safety rules determine which action is permitted.

## Key features

- Website and Instagram-style intake, normalized identities and idempotent webhook receipts.
- Schema and evidence validated extraction, bounded repair, missing-information questions and score explanations.
- Persistent activity, workflow checkpoints, conversations, simulated booking and review tickets.
- Evaluation dashboard based on generated benchmark data.

## Product screenshots

![Relay AI synthetic pipeline overview](docs/screenshots/01-overview.png)

![Offline evaluation dashboard showing 98.0% accuracy on 50 scenarios](docs/screenshots/evaluation-20261218T002122Z-offline.png)

The capture index includes lead details, meetings, guardrails and a mobile viewport. [Screenshots](docs/screenshots/README.md)

## System architecture

React reads FastAPI projections. LangGraph coordinates qualification, safety and CRM writes. SQLite stores both CRM data and separate workflow checkpoints. [Architecture](docs/architecture.md)

## End-to-end workflow

![Relay AI workflow diagram showing sources, qualification, CRM, scoring, routes and failure recovery](docs/relay-ai-workflow.svg)

[Download the one-page workflow PDF](docs/relay-ai-workflow.pdf) · [Technical workflow diagrams](docs/workflow.md)

## Technology stack

Python 3.12, FastAPI, Uvicorn, Pydantic, SQLite, LangGraph, LangChain, HTTPX, Groq and NVIDIA adapters, Pytest, React, TypeScript, Vite, Recharts and Playwright.

## Technology selection rationale

LangGraph gives a traceable workflow and persistent human interruption. FastAPI and Pydantic give typed boundaries. SQLite enables a portable local installation. React exposes the evidence without requiring a hosted service.

## AI agent design

The model proposes facts. Python controls scores, consent, status, delivery and bookings. Offline mode uses rules, replay mode uses frozen fixtures and live mode calls the selected provider. [Prompt pack](prompts/README.md)

## Structured lead qualification

Unknown fields remain null. Pydantic checks output shape, and evidence checks validate claims against the source. The extractor can retry transient failures and repair malformed output within its configured budget. [Qualification design](docs/qualification_agent.md)

## Lead scoring methodology

Service fit 35, confirmed INR funding 25, deadline 15, purchase intent 15 and authority 10. Hot needs at least 90 with a supported project, qualifying budget and urgency. Warm supported projects usually score 50–89. Ineligible enquiries are Cold. Confidence and safety can override the route. [Scoring rubric](docs/scoring_rubric.md)

## CRM and deduplication

Normalized email, phone and handle resolve identity. Reusing the same contact identifier across requests intentionally links enquiries to the same CRM lead and merges previously confirmed facts (so testing a fresh Hot/Warm/Cold classification independently requires a unique email/phone per test case). A source-scoped event fingerprint protects replays. Mismatched reuse returns 409 and conflicting identifiers require review. [Database architecture](docs/database_architecture.md)

## Guardrails and reliability

Prompt injection, sensitive content and consent are checked before actions. Approved templates contain bounded variables. CRM transactions, bounded retries and the sanitized error queue cover local failures. [Security audit](docs/security_audit.md)

## Human-in-the-loop

Inspect a pending ticket, its rationale and version, then assign or review it. Workflow interrupts persist. A separate authorized resume call rechecks consent and status. [Review workflow](docs/human_review_workflow.md)

## Evaluation results

The 50-scenario offline benchmark (`Run 20261218T002122Z_offline`) measured **98.0% accuracy** (49/50, PASS `>=` 85%), **94.7% Hot recall** (18/19; `ADV_007` is the sole remaining miss due to the enforced `sensitive` security hold pending human adjudication), **0.982 macro F1** (PASS `>=` 0.85), **97.7% field extraction accuracy** (PASS `>=` 90%), **100.0% routing accuracy** (50/50, PASS `>=` 95%), and **5/5 duplicate scenarios** (PASS). [Evaluation report](docs/evaluation_report.md) · [Human adjudication guide](docs/human_adjudication.md)

## Prompt comparison

Offline `v1` and `v2` use the same rule extractor and tie at **98.0% accuracy**, **94.7% Hot recall**, **97.7% field extraction**, and **100.0% routing**. The original 43-event replay fixture comparison measured **90.2% vs. 99.6% field accuracy** from authored outputs ([Replay comparison](evaluation/reports/prompt_comparison.md)). On live Groq (`qwen/qwen3.8-27b`), a 21-scenario paired comparison prior to the extraction and prompt fixes measured **76.19% (`v1`) vs. 66.67% (`v2`) accuracy** with zero quota failures; after the fixes, a targeted 10-scenario live `v2` retest across all previously failing live cases passed **10/10** (**100.0% accuracy**, **100.0% Hot recall**, **100.0% routing**, **98.33% field extraction**, `17,015` total tokens). Unknown token pricing remains unset (`null`).

## Project structure

| Path | Purpose |
|---|---|
| app/ | Capture, extraction, workflow, CRM, actions, API and providers |
| config/ | Versioned scoring and safety policies |
| frontend/ | React operator dashboard and browser audit script |
| prompts/ and templates/ | Actual qualification prompts and approved deterministic replies |
| evaluation/ | Synthetic datasets, runners, metrics and generated results |
| relay-n8n/ | Optional isolated workflow transport and workflow export |
| samples/, scripts/, tests/ | Synthetic payloads, demo commands and regression checks |
| docs/ | Assessment evidence, screenshots and submission materials |

## Prerequisites

Python 3.12, Node.js 24/npm, PowerShell for the commands above, and Git for publication preparation. The clean audit used Python 3.12.10 and Node.js 24.14.0. Live services are optional for local startup.

## Installation

Quick start installs the backend requirements and uses the frontend lockfile. In macOS/Linux use `python3.12 -m venv .venv`, `.venv/bin/python` and `npm` in place of their Windows forms.

## Environment variables

| Setting | Purpose |
|---|---|
| LLM_MODE | offline, replay or live |
| LLM_PROVIDER | groq, nvidia or httpx |
| GROQ_API_KEY and GROQ_MODEL | Optional live Groq credentials and model |
| NVIDIA_API_KEY and NVIDIA_MODEL | Optional live NVIDIA credentials and model |
| PROMPT_VERSION, LLM_MAX_ATTEMPTS, LLM_TIMEOUT_SECONDS | Qualification controls |
| DATABASE_PATH or RELAY_DB | Local CRM path |
| WORKFLOW_REVIEWER_TOKEN | Shared secret for local staff functions |
| DELIVERY_MODE, CALENDAR_MODE, ALLOW_EXTERNAL_SENDS | Integration controls |
| VITE_API_BASE_URL | Optional public API origin. Leave blank for the local proxy. |

For live qualification set `LLM_MODE=live`, choose `LLM_PROVIDER`, supply its key privately in `.env`, and restart. GET `/api/v1/llm/status` reports configuration. A synthetic POST `/api/v1/qualify` performs actual inference and may incur provider charges. [Provider setup](docs/llm_integration.md)

## Database initialization

Use a new demo path. Existing CRM migrations run on startup, or initialize explicitly with `.\.venv\Scripts\python.exe -m app.database.connection`. Back up existing SQLite files and sidecars before production-like migration testing. [Database schema](docs/database_schema.md)

## Backend startup

~~~powershell
$env:DATABASE_PATH = 'assessment-demo.db'
$env:LLM_MODE = 'offline'
$env:DELIVERY_MODE = 'simulation'
$env:CALENDAR_MODE = 'simulation'
$env:ALLOW_EXTERNAL_SENDS = 'false'
.\.venv\Scripts\python.exe -m uvicorn app.main:create --factory --host 127.0.0.1 --port 8000 --no-access-log
~~~

## Frontend startup

Open a second PowerShell terminal and run `Set-Location frontend` then `npm.cmd run dev -- --host 127.0.0.1`. Use the default proxy to reach the API. `RELAY_API_TARGET` sets a different local development target.

## Demo data setup

Run `.\.venv\Scripts\python.exe -m scripts.seed_demo --database assessment-demo.db`. All example contacts are synthetic. The exact demonstration messages and outcomes are in [demo inputs](docs/demo_inputs.md).

## Running tests

~~~powershell
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\python.exe -m pytest -q
Push-Location frontend
npm.cmd run build
npm.cmd test
Pop-Location
~~~

The build includes TypeScript validation. No lint script is defined. [Test report](docs/test_report.md)

## Running evaluation

~~~powershell
.\.venv\Scripts\python.exe -m evaluation.run --mode offline
.\.venv\Scripts\python.exe -m evaluation.run --suite reliability
.\.venv\Scripts\python.exe -m evaluation.run --suite safety
.\.venv\Scripts\python.exe -m evaluation.runners.qualification_evaluator --stage final
.\.venv\Scripts\python.exe -m evaluation.runners.scoring_evaluator
.\.venv\Scripts\python.exe -m evaluation.runners.phase7_evaluator
.\.venv\Scripts\python.exe scripts/export_adjudication_sheet.py
~~~

## API documentation

See [Swagger](http://127.0.0.1:8000/docs), [ReDoc](http://127.0.0.1:8000/redoc) and the [API guide](docs/api_documentation.md). The primary endpoints are `POST /webhooks/website`, `POST /webhooks/instagram`, `POST /webhooks/whatsapp`, `GET /leads` and `GET /leads/{id}`.

## Example payloads

~~~json
{"submission_id":"web-demo-1","form":{"name":"Synthetic Buyer","email":"buyer@example.test","message":"Need a website in 20 days. Confirmed budget INR 100000."}}
~~~

~~~json
{"mid":"ig-demo-1","sender":{"username":"synthetic_buyer","email":"buyer@example.test"},"text":"Following up on our website project."}
~~~

Reuse an identical ID/body to verify replay. The cross-channel request above uses a new source ID and the same email. [Payload contracts](docs/payload_examples.md)

## Assumptions

Local assessment, synthetic identities, supported technology services and INR scoring. Shared reviewer roles are intended for this demo. Meta and n8n transport are optional. [Integration guides](docs/n8n_integration.md) · [Instagram](docs/instagram_integration.md) · [WhatsApp](docs/whatsapp_integration.md)

## Limitations

Google Meet, SMTP, Meta and n8n need separate verified configuration. The direct assessment demo uses the simulated calendar. Free-tier Groq rate limits (100 req/day/model) restrict full 50-scenario paired live reruns, live USD cost requires configured pricing, bare English `85k` currency inputs intentionally hold for currency confirmation, `ADV_007` awaits human adjudication, and confidence is heuristic. The production delivery, authentication and retention requirements are documented in the audit.

## Future improvements

Complete independent human adjudication ([Human adjudication guide](docs/human_adjudication.md)), run full 50-scenario live paired comparisons without free-tier daily quota caps, validate external bookings, SMTP and Meta live delivery, implement provider reconciliation and adopt authenticated staff identities. [Mini PRD](docs/mini_prd.md)

## AI assistance disclosure

OpenAI Codex assisted design, code, debugging, tests, synthetic datasets, documentation and final verification. The candidate should review the disclosure and reflection. [Full disclosure](docs/ai_assistance.md) · [Reflection](docs/reflection.md)

## Author

**Suvakovan S** · AI Engineer (AI Workflows) assessment for Prewise Digital

[Submission report](docs/submission_report.md) · [Compliance matrix](docs/assessment_compliance.md) · [Demo narration](docs/demo_script.md) · [Interview preparation](docs/interview_preparation.md) · [GitHub preparation](docs/github_preparation.md) · [Submission checklist](docs/submission_checklist.md)

[Scoring rubric PDF](docs/scoring_rubric.pdf) · [Mini PRD PDF](docs/mini_prd.pdf)
