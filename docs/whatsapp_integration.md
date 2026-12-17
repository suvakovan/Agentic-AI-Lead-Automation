# WhatsApp Cloud API integration

This receiver accepts signed Meta WhatsApp Cloud API webhooks (`POST /webhooks/meta/whatsapp`) and optionally sends live WhatsApp replies via the Graph API. Meta delivery requires a Meta Developer App with the WhatsApp product, a WhatsApp Business phone number (sandbox test number or production business number), and a publicly accessible HTTPS tunnel/reverse proxy.

## Configure `.env`

Set the following values privately in the ignored root `.env` file (never paste tokens or secrets into source files):

```dotenv
WHATSAPP_ENABLED=true
WHATSAPP_VERIFY_TOKEN=your-random-verification-token
WHATSAPP_APP_SECRET=your-meta-app-secret
WHATSAPP_PHONE_NUMBER_ID=your-whatsapp-phone-number-id
WHATSAPP_ACCESS_TOKEN=your-meta-access-token
WHATSAPP_API_VERSION=v22.0

# Keep simulation while testing inbound capture only, or enable live WhatsApp replies:
DELIVERY_MODE=whatsapp
ALLOW_EXTERNAL_SENDS=true
```

Phone validation accepts Indian `+91` mobile numbers (`+91` + 10 digits starting `6`–`9`).

## Run locally and expose over HTTPS

Start the local dashboard/API (keep on localhost only), then start the separate WhatsApp webhook receiver in another PowerShell terminal with `--no-access-log`:

```powershell
# Terminal 1: Local CRM + UI (use the same DATABASE_PATH as .env, e.g. relay.db)
.\start.ps1 -Database relay.db -OpenBrowser
```

Or from Windows Command Prompt (`cmd.exe`):

```bat
cd /d C:\Users\Solitude\agentic-lead-automation
start.bat --database relay.db --open-browser
```

```powershell
# Terminal 2: WhatsApp webhook receiver
.\.venv\Scripts\python.exe -m uvicorn app.meta_whatsapp:create --factory --host 127.0.0.1 --port 8002 --workers 1 --no-access-log --no-proxy-headers
```

Expose **only** port `8002` with an HTTPS tunnel (do not expose port `8000`):

```powershell
cloudflared tunnel --url http://127.0.0.1:8002
# or: ngrok http 8002
```

## Configure Meta Webhooks

1. In Meta's App Dashboard, open your WhatsApp **Webhooks / Configuration** panel.
2. Set **Callback URL** to `https://<your-tunnel-host>/webhooks/meta/whatsapp`.
3. Set **Verify token** to the exact `WHATSAPP_VERIFY_TOKEN` from `.env`, then click **Verify and save**.
4. Subscribe to the **`messages`** webhook field.
5. Send a WhatsApp message from an authorized `+91` test recipient to Meta's test number and inspect the lead and thread in Relay AI.

## Processing notes

- Incoming text messages are verified with `X-Hub-Signature-256` and stored in `DATABASE_PATH.whatsapp.sqlite` before returning HTTP `200`.
- Status webhooks (`statuses`) and non-text payloads are safely skipped.
- Free-form text replies succeed within Meta's 24-hour customer service window; proactive reminders outside 24 hours require Meta-approved template messages.
