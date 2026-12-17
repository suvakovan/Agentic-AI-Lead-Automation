# Instagram messaging receiver

This receiver accepts signed Meta Instagram text-message webhooks and submits them to the existing lead workflow. Meta account setup and actual delivery require a configured Meta app, an Instagram Professional account and a publicly accessible HTTPS endpoint. The application has not been verified against a real Meta account.

## Configure the local application

Set the following values privately in the ignored root `.env` file. Use your Meta app's real app secret, choose a random verification token, and enter the Instagram Professional account ID associated with the app.

~~~dotenv
META_VERIFY_TOKEN=your-random-verification-token
META_APP_SECRET=your-meta-app-secret
META_INSTAGRAM_ACCOUNT_ID=your-instagram-professional-account-id
~~~

The verification token is a value you choose. The app secret comes from Meta. They serve different purposes. Never send either in customer messages or commit them. The receiver refuses to start when any of the three values is missing.

Set `LLM_MODE=offline` for local rules, or configure `LLM_MODE=live`, `LLM_PROVIDER=groq`, and a valid `GROQ_API_KEY` for real model inference. Live inference transmits the sanitized message to the selected provider and may incur charges. Use real customer information only when you have the appropriate authorization.

Start the main local application for the dashboard and CRM, then start the separate receiver in another PowerShell terminal.

~~~powershell
cd C:\Users\Solitude\agentic-lead-automation
.\.venv\Scripts\python.exe -m uvicorn app.main:create --factory --host 127.0.0.1 --port 8000 --no-proxy-headers
~~~

~~~powershell
cd C:\Users\Solitude\agentic-lead-automation
.\.venv\Scripts\python.exe -m uvicorn app.meta_instagram:create --factory --host 127.0.0.1 --port 8001 --workers 1 --no-access-log --no-proxy-headers
~~~

Keep both processes running from the same working directory with the same DATABASE_PATH. The receiver has its own worker and does not expose the main API. Use one receiver process. Keep access logging disabled so verification-token query strings are not written to logs.

## Configure Meta

1. Set up an eligible Meta app and connect the Instagram Professional account. Grant the permissions for the chosen Meta login path. The permissions shown in the supplied documentation apply to its Facebook Login path. Instagram Login uses different permissions. Meta's app mode and review requirements depend on the account and access level.
2. Make only the receiver reachable over public HTTPS using an HTTPS reverse proxy or a tunnel you control. Point it to `http://127.0.0.1:8001`. Configure the proxy to omit query strings from access logs. Do not publish port 8000, which contains local CRM and staff APIs.
3. In Meta's app dashboard, configure the Instagram messaging webhook callback as `https://YOUR-PUBLIC-HOST/webhooks/meta/instagram`. Enter exactly the same verification token as `META_VERIFY_TOKEN`.
4. Subscribe to the `messages` field and complete any account-level subscription required by your Meta login path.
5. Send a text message from an authorized test account. Check the lead in the local dashboard. Meta app mode, permissions, account access and review can restrict which accounts generate events.

The callback responds to the verification challenge and validates `X-Hub-Signature-256` with the app secret before accepting events. See [Meta's webhook setup](https://developers.facebook.com/docs/graph-api/webhooks/getting-started/) for the verification and signature protocol.

## Processing and limits

Accepted messages are written to `DATABASE_PATH.meta.sqlite` before the callback returns HTTP 200. A background worker reads the durable queue, retries failures with capped backoff and uses the existing event idempotency checks. Successful processing removes the queued message body, retaining its digest and completion marker. Failed queued messages retain their text until processed. Protect and back up this file along with the CRM and workflow checkpoint database.

The Meta account ID and sender-scoped ID are hashed together for a separate CRM identity. They are not treated as Instagram usernames. The account ID and Meta message ID are hashed into the event ID. Cross-channel matching requires an actual matching email or phone supplied in the text. Echoes, deleted messages, unsupported media and notifications without text are skipped. Attachments, comments, message edits and handoff notifications are not processed. No Instagram replies are sent. Existing follow-up and meeting actions remain simulated.

The worker currently retries failed entries indefinitely with a maximum five-minute interval. It is designed for a single local receiver, not distributed deployment. A crash may replay an already processed event, which the existing CRM idempotency rules handle. Large batches and slow model responses can create queue delay.

To inspect the queue without displaying message bodies:

~~~powershell
.\.venv\Scripts\python.exe -c "import sqlite3; from app.config import load_settings; p=load_settings().database_path+'.meta.sqlite'; db=sqlite3.connect(p); print('Pending, completed:', db.execute('SELECT sum(completed=0),sum(completed=1) FROM incoming').fetchone()); print('Failures:', db.execute('SELECT count(*) FROM incoming WHERE completed=0 AND attempts>0').fetchone()[0]); db.close()"
~~~

Stop the receiver before deleting or copying its queue. For operational use, provide monitoring, retention controls and a production-ready deployment. Do not expose the existing dashboard directly to the internet.
