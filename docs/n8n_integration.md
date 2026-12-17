# Local n8n integration

Relay remains the source of truth for validation, LangGraph execution, CRM, scoring, consent, simulated actions and review. n8n transports requests to the existing ingestion endpoints and returns a restricted receipt. The direct simulator path remains available.

~~~mermaid
flowchart LR
  UI[Simulator] -->|Direct| API[Relay ingestion]
  UI -->|n8n| Gateway[Authenticated Relay gateway]
  Gateway --> N[n8n webhook]
  N --> API
  API --> Graph[LangGraph and CRM]
  Graph --> N
  N --> Gateway
  Gateway --> UI
~~~

## Configuration

The selected n8n version is 2.50.15 and its npm metadata requires Node >=24. Installation is isolated in relay-n8n/runtime. The runtime and profile are not committed.

~~~cmd
cd /d C:\Users\Solitude\agentic-lead-automation
npm install --prefix relay-n8n\runtime --no-audit --no-fund
.\start.bat --with-n8n
~~~

The launcher uses local ports 8000, 5173 and 5678. It checks both 5678 and 5679 before starting n8n and never terminates an unrelated listener. It starts an isolated n8n profile. When n8n cannot start, the Relay application stays in direct mode. On Windows PowerShell use `.\start.ps1 -WithN8n`. To use another backend port, add `--backend-port 8001` to start.bat and change both HTTP Request node URLs in n8n to that port before publishing. The React proxy follows the launcher's backend port.

Configure the following privately in the ignored root .env file. Choose a random secret, create an n8n Header Auth credential using header name X-Relay-Webhook-Secret and the same value, and assign it to both Webhook nodes. The workflow is deliberately exported without credentials and cannot be used securely until configured. Set WORKFLOW_REVIEWER_TOKEN separately for staff access.

~~~dotenv
N8N_ENABLED=true
N8N_BASE_URL=http://127.0.0.1:5678
N8N_WEBHOOK_SECRET=your-private-random-secret
N8N_CONNECT_TIMEOUT_SECONDS=5
N8N_READ_TIMEOUT_SECONDS=240
~~~

Restart Relay after configuration. n8n must be bound to localhost. Do not forward incoming webhook headers to Relay, store secrets in exported workflows, or use this setup on the public internet. n8n's [Webhook node documentation](https://docs.n8n.io/integrations/builtin/core-nodes/n8n-nodes-base.webhook/) describes credential configuration.

## Import and activate

Open http://127.0.0.1:5678. Finish the owner setup if this is a new profile. Import relay-n8n/workflows/relay-ai.json using the editor. Set both Header Auth credentials, review the backend URLs and publish the workflow. The production endpoints must be /webhook/relay-ai/instagram and /webhook/relay-ai/website. A reachable n8n server does not prove a workflow is published or usable.

Use the Automation page to view connection status and Relay's integration history. In Lead Simulator, select Direct API or n8n Workflow. The n8n path requires the reviewer token in Settings. The route returns only a limited receipt and the simulator loads lead details separately from Relay.

## Outcome and recovery

An unreachable n8n service produces a connection error. A timeout or invalid response after submission is recorded as OUTCOME_UNKNOWN because the backend may have committed the event. Retrying unchanged simulator input retains its event ID within the same browser tab, including across a reload. Repeating a successful submission also reuses the ID to demonstrate webhook replay. Select Submit Another Lead to deliberately create a new event with the same inputs. Only a digest of the form and the event ID are retained in session storage. Closing the tab can lose this retry reference. Do not assume the event failed or switch paths with a new ID. Existing CRM receipts and event locks prevent normal duplicate effects. Raw message payloads are not stored in the Relay integration audit. n8n execution retention must also be configured appropriately.

Relay makes the routing decision. The example workflow reflects the recorded outcome using visual Hot, Warm, Cold, human review, opt-out and duplicate branches. The branches create no additional business effects. Backend errors terminate the n8n execution and are reported by the gateway. Live progress streaming is not implemented. The gateway does not silently retry failed requests.

All customer delivery and calendar actions should remain simulated during local assessment. Live AI requires an independently configured and verified provider. No live provider or real n8n execution is implied by a server health response.
