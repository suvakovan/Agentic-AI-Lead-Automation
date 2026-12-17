# Public assessment demo

The hosted entry point opens the dashboard directly without a password. Anyone with the URL can view and change the shared synthetic demo data. Offline extraction and simulated delivery remain enforced. Real customer data and real messaging are outside this public demo.

The private Gateway mode remains available for regression tests. Meta callbacks still require the configured verification token and signed event payloads. The service keeps its internal reviewer secret on the server.

# Deployment reference

Deploy the repository root as one service. The Dockerfile builds the React application with Node 24, then serves it together with FastAPI using Python 3.12. The local launcher still enforces loopback access. The hosted entry point allows public assessment access. This configuration is for a single operator testing synthetic leads with simulated delivery.

## Deployment

1. Select the branch containing this Dockerfile, use one replica and attach a persistent volume at `/data`. The CRM, workflow checkpoints, locks and optional WhatsApp queue live on that volume. Back up the whole volume before a migration.
2. Configure **three independent random values** in the Railway service Variables panel. Use at least 32 random bytes each for `RELAY_DEMO_PASSWORD`, `WORKFLOW_REVIEWER_TOKEN` and `WHATSAPP_VERIFY_TOKEN`. Never include them in Git, screenshots, Vite variables or public URLs.
3. Set `PORT=8080`, `DATABASE_PATH=/data/relay.db`, `APP_ENV=demo`, `LLM_MODE=offline`, `DELIVERY_MODE=simulation`, `CALENDAR_MODE=simulation`, `ALLOW_EXTERNAL_SENDS=false`, `WHATSAPP_ENABLED=false`, `EMAIL_ENABLED=false` and `N8N_ENABLED=false`. To load eight example leads on first boot only, set `RELAY_SEED_DEMO=true`.
4. Wait for the `/healthz` probe to pass. Route a Railway HTTPS domain to 8080 only when public access to the login page is intended. Keep one worker. Do not expose the local development ports.
5. Private Gateway mode only. Sign in at the root URL with the value of `RELAY_DEMO_PASSWORD`. Sign out under Settings. The session uses an HttpOnly secure cookie and expires after four hours or a restart. The reviewer credential stays on the server. Unauthenticated JSON requests to `/leads` should return HTTP 401.

## WhatsApp

The callback path is `/webhooks/meta/whatsapp`. Enter the full HTTPS URL and the matching `WHATSAPP_VERIFY_TOKEN` in Meta. The challenge can be verified before inbound events are enabled. POST requests return 503 until the signed receiver is configured. For authorized synthetic tests only, add `WHATSAPP_APP_SECRET` and `WHATSAPP_PHONE_NUMBER_ID` in Railway and set `WHATSAPP_ENABLED=true`. Verify delivery in Meta and subscribe to the messages field. Leave external sends disabled. A verified challenge alone does not prove incoming messages are being processed.

## Operations

Use `python -m pytest tests/test_hosted.py -q` to test the session, duplicate handling and signed receiver. A full frontend build uses `npm ci` and `npm run build` under frontend. A single Railway service runs the embedded graph. The separate n8n editor and runtime are outside this deployment. The assessment host rejects live inference and live delivery. Before using real customer data, implement individual staff accounts, role checks, abuse protection, retention, monitoring and backups.
