# NVIDIA NIM qualification

The FastAPI factory loads configuration once. The same `Extractor.qualify(lead)` handles normalized webhook enquiries and diagnostic requests. Only live mode contacts a provider. NVIDIA Nemotron 3.5 Super VL is the requested primary model. Its [NIM chat API](https://build.nvidia.com/nvidia/nemotron-3.5-super-vl-120b-a12b/apireference) supports constrained JSON and thinking controls. This application sends text only. Model selection does not imply a measured performance advantage.

## Configuration

| Variable | Template value |
| --- | --- |
| NVIDIA_API_KEY | Empty |
| NVIDIA_MODEL | nvidia/nemotron-3.5-super-vl-120b-a12b |
| NVIDIA_BASE_URL | https://integrate.api.nvidia.com/v1 |
| LLM_PROVIDER | nvidia |
| LLM_MODE | offline |
| LLM_TEMPERATURE | 0.1 |
| LLM_MAX_TOKENS | 1024 |
| LLM_TIMEOUT_SECONDS | 30 |
| LLM_MAX_ATTEMPTS | 3 |
| LLM_REVIEW_THRESHOLD | 0.65 |
| PROMPT_VERSION | v2 |

Run commands from the repository root in Windows PowerShell.

~~~powershell
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\python.exe -m pytest -q
~~~

Set the credential through a private process environment or edit the ignored `.env` locally. Never paste secrets into commands, screenshots or shared files. Process settings override file settings even across aliases. An old process key can shadow a newly edited file. If choosing the file, remove that process override in the server shell with `Remove-Item Env:NVIDIA_API_KEY -ErrorAction SilentlyContinue`. Restart the server after editing settings.

Within each source, LLM_MODE precedes RELAY_MODE, PROMPT_VERSION precedes RELAY_PROMPT and LLM_TIMEOUT_SECONDS precedes LLM_TIMEOUT. RELAY_DB precedes DATABASE_PATH. RELAY_MODEL precedes LLM_MODEL for the HTTPX adapter. With only legacy mode settings and no provider choice the adapter remains HTTPX. Select LLM_PROVIDER=httpx explicitly when migrating legacy deployments to the new template. It uses RELAY_ENDPOINT and RELAY_API_KEY only. NIM uses its own key, model and restricted HTTPS endpoint. Missing LLM_MAX_ATTEMPTS inherits MAX_RETRY_ATTEMPTS or MAX_RETRIES. The upper bound is ten.

## Modes and verification

* Offline runs local rules only.
* Replay looks up the SHA-256 digest of the enquiry in the selected frozen example set. A miss uses local message-only rules and reports provider offline. Without any mode setting the original replay default is retained.
* Live calls the selected provider. Failures never switch to examples or offline rules.

Run the following explicit smoke check separately. It forces NVIDIA live mode and a one-attempt limit even when the service uses offline mode. One synthetic request may incur a charge.

~~~powershell
.\.venv\Scripts\python.exe .\scripts\test_nvidia_connection.py
~~~

Exit 0 means the response passed schema, evidence and expected synthetic fact checks. Exit 2 means a missing key. Exit 1 means a failed request or invalid result. If authentication fails, check the effective key and model access before retrying. The presence flag from GET /api/v1/llm/status only reports configuration.

~~~powershell
$env:LLM_MODE = 'offline'
$env:LLM_PROVIDER = 'nvidia'
.\.venv\Scripts\python.exe -m uvicorn app.main:create --factory --host 127.0.0.1 --port 8000
~~~

Set LLM_MODE to replay or live in the server shell before starting to change modes. Keep this unauthenticated prototype on loopback with synthetic input only. Live mode sends redacted enquiry text and provided business fields to the selected service. Free text can still contain names or identifying details. Use authentication, authorization, consent checks and a privacy review before production use.

## Provider behavior and auditing

The pinned ChatNVIDIA 1.5.0 client accepts max_completion_tokens and sends max_tokens. Non-streaming invoke supplies stream=false. The SDK maps thinking_mode=false to chat_template_kwargs.enable_thinking=false. Native JSON Schema constrains Facts. A 400 or 422 permits a single downgrade to prompt-only JSON without optional format or thinking arguments. The model, credential and validation remain unchanged. No SDK structured-output fallback chain is used.

All attempts share one limit. Transport timeouts, connection failures, HTTP 408, 429 and server errors use exponential waits starting at 0.1 s, capped at 2 s before applying Retry-After. A larger server delay wins. A wait beyond the configured request timeout causes escalation. Missing credentials, 401 and 403 stop immediately. The timeout applies to transport operations, not an overall deadline for multiple attempts. Exhaustion sends webhook leads to review and records a sanitized llm incident. Diagnostic requests return 503 and leave the CRM untouched.

Webhook history records an extraction entry with correlation and lead IDs, hashed source event, mode, provider, model, version, prompt hashes, attempts, retries, latency, usage, validation, confidence, status and sanitized errors. Provider counts are accumulated when available. Inspect usage_complete and individual attempts for missing usage. Unknown live costs are null. Offline compute incurs no inference fee. The legacy price settings apply only to HTTPX. Neither raw customer content, model reasoning nor authorization headers belong in audit entries.

The existing workflow serializes matching event IDs and checks saved receipts before inference. It uses separate local checkpoint storage and hands the prepared result to the short CRM transaction. Identity and consent are rechecked at commit. A repeat of a committed event reuses the receipt. A crash after a provider accepts a request but before a durable result exists can still require another request within the attempt allowance. Back up the CRM and its companion workflow SQLite file together with workers stopped.
