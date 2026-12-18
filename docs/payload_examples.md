# Testing simulated lead capture

Start the API from the repository root in PowerShell.

~~~powershell
.\.venv\Scripts\python.exe -m uvicorn app.main:create --factory --host 127.0.0.1 --port 8000 --reload --reload-dir app
~~~

In a second terminal, send the two synthetic examples. These requests write to the running server's configured CRM.

> **Testing note:** Relay AI matches existing leads by email, phone, or handle and retains previously confirmed facts (`budget_inr`, `timeline_days`, `role`, `need`) across follow-ups. To evaluate a new `Hot`, `Warm`, `Cold`, or `Review` message independently, supply a fresh unique `email` (or `phone`/`username`) that has not been used before.

~~~powershell
$api = 'http://127.0.0.1:8000'
$ig = Get-Content -Raw -Encoding UTF8 .\samples\instagram\direct_message.json
$web = Get-Content -Raw -Encoding UTF8 .\samples\website\contact.json
$first = Invoke-RestMethod -Method Post -Uri "$api/webhooks/instagram" -ContentType 'application/json; charset=utf-8' -Body $ig
$second = Invoke-RestMethod -Method Post -Uri "$api/webhooks/website" -ContentType 'application/json; charset=utf-8' -Body $web
$first,$second | Select-Object lead_id,event_id,source,status,duplicate,next_action
Invoke-RestMethod "$api/leads/$($first.lead_id)/history"
~~~

## Instagram direct message

~~~json
{
  "mid": "ig_msg_001",
  "sender": {
    "username": "arjun_demo",
    "name": "Arjun Kumar",
    "email": "arjun@example.test"
  },
  "text": "I need an ecommerce website within 20 days. My budget is 150000 INR."
}
~~~

## Website contact form

~~~json
{
  "submission_id": "web_form_001",
  "form": {
    "name": "Arjun Kumar",
    "email": "arjun@example.test",
    "phone": "+919000000001",
    "message": "I would like to discuss an ecommerce website for my business."
  }
}
~~~

## Observed result in a fresh offline CRM

The two submissions produced one lead, two captures and one simulated invitation. The second, less specific enquiry moved the lead to Review under the existing policy. The following extracts show the receipt fields. The full response also contains the previous CRM detail fields.

~~~json
{
  "success": true,
  "lead_id": 1,
  "event_id": "ig_msg_001",
  "source": "instagram",
  "lead_source": "instagram",
  "status": "Invited",
  "processing_status": "processed",
  "duplicate": "new",
  "is_duplicate": false,
  "timestamp": "2026-12-17T02:16:47.471432+00:00",
  "correlation_id": "a9ad78a4-5178-42ac-8ebf-362ced16753e",
  "next_action": "await_meeting_preference",
  "message": "Lead captured successfully."
}
~~~

~~~json
{
  "success": true,
  "lead_id": 1,
  "event_id": "web_form_001",
  "source": "website",
  "lead_source": "instagram",
  "status": "Review",
  "processing_status": "processed",
  "duplicate": "matched",
  "is_duplicate": false,
  "timestamp": "2026-12-17T02:16:47.542483+00:00",
  "correlation_id": "07d262d4-6000-409c-831b-3614e6d90862",
  "next_action": "human_review",
  "message": "Enquiry linked to an existing lead."
}
~~~

## Swagger checks

1. Open [Swagger UI](http://127.0.0.1:8000/docs) and expand **Simulated webhooks**.
2. Choose the Instagram POST operation, click **Try it out**, replace the body with the first JSON object and click **Execute**.
3. Repeat the same request. Verify HTTP 200, the same lead ID, a new correlation ID and `is_duplicate=true`.
4. Change the text under the same mid. Verify 409. Try an unsupported message type and verify 422.
5. Send the website example through the website operation. Open the lead's history and messages. Use fresh IDs or an empty demonstration CRM for a first-time result.

## Simulator

~~~powershell
.\.venv\Scripts\python.exe .\scripts\simulate_webhooks.py --scenario batch
.\.venv\Scripts\python.exe .\scripts\simulate_webhooks.py --scenario cross-channel
.\.venv\Scripts\python.exe .\scripts\simulate_webhooks.py --scenario replay
~~~

Other scenarios are `instagram`, `website`, `multilingual`, `incomplete` and `adversarial`. Set `--port 8001` for another loopback port. The batch submits 20 fixture files and deliberately repeats one request. Stable event IDs allow safe repeat runs. The simulator exits nonzero on transport errors, HTTP failures or failed scenario checks. It does not print contacts or message bodies.

The [sample folders](../samples/) are separate from the evaluation dataset. See [validation rules](data_normalization.md) for the accepted fields and [API documentation](api_documentation.md) for failures and response semantics.
