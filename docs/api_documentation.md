# Local CRM HTTP API

Base URL is [http://127.0.0.1:8000](http://127.0.0.1:8000). See [Swagger UI](http://127.0.0.1:8000/docs), [ReDoc](http://127.0.0.1:8000/redoc) and the [OpenAPI schema](http://127.0.0.1:8000/openapi.json). Use synthetic examples only. The API rejects non-loopback clients. Phase 5 workflow routes require a reviewer token. Legacy CRM reads and simulated webhook intake retain local development access. Production requires authenticated and authorized staff access, verified webhook senders and TLS.

## Reads

| Method and path | Result | Query parameters |
| --- | --- | --- |
| GET /leads | Lead summaries without contact data, newest update first | score or classification, source, status, review_status, search |
| GET /leads/{lead_id} | Current lead with contact, facts, scoring, history and outbox | None |
| GET /leads/{lead_id}/history | Sanitized activity in insertion order | Pagination |
| GET /leads/{lead_id}/messages | Approved templates with simulated delivery state, timestamps and retries | Pagination |
| GET /reviews | Review queue, newest first | status, lead_id |
| GET /errors | Database errors, newest first | resolved, stage, lead_id |
| GET /analytics/summary | Counts of leads, classifications, statuses, original sources, events, simulated deliveries, pending reviews, unresolved errors and opt-outs | None |

Collection responses are arrays. The `X-Total-Count` response header counts all matching rows before pagination. Use a 1-based `page` and `page_size` or a zero-based `offset` and `limit`. Page sizes range from 1 to 200 and default to 50. A bare `GET /leads` preserves the original full-list behavior. A filter or pagination parameter opts into paginated results.

- Tier values are Hot, Warm and Cold. The numeric score is `points`.
- Source is instagram or website. The filter matches any recorded interaction. The returned source and source summary use first contact.
- Lead status uses the [stored names](database_schema.md). Review status accepts open, assigned, resolved or cancelled.
- Search matches a literal substring of name, normalized email, phone, handle, company or service. SQLite lowercasing is ASCII-based. Avoid putting real identifiers in URLs.
- Error stages include llm and delivery. Storage outages are recorded separately in the [fallback queue](database_architecture.md).
- Summary counts are global. Pending review includes open and assigned work. Logged messages represent simulated successes.

## Mutations

| Method and path | Request and behavior |
| --- | --- |
| POST /webhooks/instagram | Simulated direct message, comment or lead form with mid, sender and text. Username is optional for lead forms |
| POST /webhooks/website | Contact form, consultation request or service enquiry with submission_id, form.message and optional contact and qualification fields |
| POST /leads/{lead_id}/time | A future ISO 8601 `when` including a UTC offset, for invited customers |
| POST /leads/{lead_id}/accept | No body or an object with a reviewer alias. Moves Review to Assigned |
| POST /leads/{lead_id}/resolve | An outcome of Qualified, Unqualified or Unsafe, with optional feedback up to 1,000 characters. Moves Assigned to Closed |

Webhook responses include a duplicate marker of new, matched, conflict or replay. Replays retain the prior result even if a later interaction changed the customer. Identity conflicts go to manual review. Reused event IDs with changed data return 409. Opt-out is terminal. Only simulated messages are stored.

### Webhook receipts

Use [request and response examples](payload_examples.md), [field constraints](data_normalization.md) and the [ingestion diagram](webhook_architecture.md). Both operations return HTTP 200 for synchronous processing, including a first capture, identity match, review referral or replay. These simulated endpoints acknowledge an event and return its workflow outcome.

| Field | Meaning |
| --- | --- |
| `success`, `message` | Whether the event was durably handled, plus a human-readable description. Successful capture can still require review |
| `event_id`, `source` | External event ID and submitting channel |
| `lead_id`, `id`, `lead_source` | CRM ID under both new and legacy names and original customer source. For a cross-channel submission, webhook source identifies the interaction. GET /leads/{lead_id} retains the original lead source |
| `status`, `processing_status` | Recorded lead state and event disposition, processed or conflict |
| `duplicate`, `is_duplicate` | The legacy label remains new, matched, conflict or replay. The Boolean is true only for an event replay |
| `timestamp`, `correlation_id` | UTC receipt time and a server-generated request UUID, also returned in X-Correlation-ID |
| `next_action` | Description of the recorded state. A replay never authorizes another send |
| `submission` | Normalized message type, source time, permitted metadata and customer answers in provided. Can be null for events stored before Phase 3 |

All existing lead detail fields remain available. The synthetic response can contain contact information. Keep it out of logs. Validation and processing errors return `success=false`, a sanitized `detail` and the correlation ID. The two POST operations document their schemas in Swagger under **Simulated webhooks**.

### Example requests in PowerShell

~~~powershell
$api = 'http://127.0.0.1:8000'
Invoke-RestMethod "$api/analytics/summary"
Invoke-RestMethod "$api/leads?classification=Hot&page_size=1"
Invoke-RestMethod "$api/leads?source=website&search=seed-01"
Invoke-RestMethod "$api/reviews?status=open"
Invoke-RestMethod "$api/errors?resolved=false"
$body = @{
    mid = 'docs-ig-001'
    sender = @{ username = 'demo_docs'; email = 'docs@example.test' }
    text = 'I need a website in 12 days. Budget INR 80000.'
} | ConvertTo-Json
$lead = Invoke-RestMethod -Method Post -Uri "$api/webhooks/instagram" -ContentType 'application/json' -Body $body
Invoke-RestMethod "$api/leads/$($lead.id)/history"
Invoke-RestMethod "$api/leads/$($lead.id)/messages"
~~~

### Example responses

A freshly seeded database returns the following from `GET /analytics/summary` before any additional submissions.

~~~json
{
  "total_leads": 18,
  "by_score": {"Hot": 6, "Warm": 4, "Cold": 8},
  "by_status": {"Followed up": 4, "Invited": 6, "Opted out": 2, "Parked": 3, "Review": 3},
  "by_source": {"instagram": 9, "website": 9},
  "webhook_events": 20,
  "messages_logged": 10,
  "pending_reviews": 3,
  "unresolved_errors": 0,
  "opted_out": 2
}
~~~

One observed response from `GET /reviews?status=open&limit=1` follows. IDs and timestamps depend on the database.

~~~json
[{
  "lead_id": 16,
  "reason": "sensitive",
  "reviewer": null,
  "status": "open",
  "decision": null,
  "feedback": null,
  "created": "2026-12-17T01:50:31.632+00:00",
  "resolved_at": null
}]
~~~

## Failure handling

| HTTP status | Meaning |
| --- | --- |
| 403 | Nonlocal access rejected |
| 404 | Unknown lead |
| 409 | Event fingerprint conflict, invalid transition or invalid meeting time |
| 422 | Invalid request body, identifier or query |
| 500 | Unexpected ingestion error. Business writes were rolled back. Use the correlation ID for investigation |
| 503 | CRM unavailable. Retry the original event ID after recovery |

Repeated delivery and extraction failures can produce a successful webhook response with a Review status. Inspect `/errors` and `/reviews` for remediation. Resolving a review marks the associated outstanding database errors resolved.

## Phase 5 workflow API

Existing webhook schemas now also return workflow_id and workflow_status. A review-producing event returns pending_review while its CRM receipt remains processed. It is never reported as a completed workflow.

| Method | Route | Contract |
| --- | --- | --- |
| GET | /api/v1/workflows/health | Check checkpoint storage |
| GET | /api/v1/workflows/{workflow_id} | Validated safe status projection |
| GET | /api/v1/workflows/{workflow_id}/history | Bounded per-node trace with durations and safe errors |
| POST | /api/v1/workflows/{workflow_id}/resume | Validated decision and persistent Command resumption |

Use Swagger's **Authorize** control or send an HTTP bearer credential. All four staff routes require a bearer token matching WORKFLOW_REVIEWER_TOKEN. The normal local server also requires that token for legacy lead accept and resolve operations. Missing server configuration returns 503, invalid credentials 401, missing workflows 404, invalid request fields 422 and conflicting decisions 409. Workflow IDs must be UUIDs. Infrastructure failures return sanitized 503 responses.

Status includes workflow_status, crm_status, awaiting_decision, action_status, risk_flags, missing_fields, budget_currency, qualification, score, provider, model_name, prompt_version, inference_attempts, retry_count, tokens_in, tokens_out and estimated_cost_usd. Unknown usage can be null. A paused workflow reports current CRM status to show subsequent consent changes. History returns bounded node timings, decisions, error categories, failure counts, recovery flags and paused_at. HTTP errors carry a correlation_id matching X-Correlation-ID. The status resource retains the workflow's original correlation ID.

POST the decision as a single JSON field.

~~~json
{"decision":"request_information"}
~~~

The five accepted decisions are approve_follow_up, request_information, reject, unsafe and close. The first two assign the lead to staff for further handling. Review decisions never override an opt-out. See [reviewer PowerShell commands](human_review_workflow.md) and [recovery](workflow_recovery.md).

## Phase 6 scoring API

| Method | Route | Contract |
| --- | --- | --- |
| GET | /api/v1/scoring/rubric | Active scoring rubric (`config/scoring_rubric_v1.json`) and SHA-256 `configuration_hash` |
| POST | /api/v1/scoring/preview | Evaluates synthetic `ScoreInput` without modifying CRM records or sending messages |
| GET | /api/v1/scoring/statistics | Aggregated scoring analytics (tier counts, averages, confidence, missing fields, source breakdown) |
| GET | /api/v1/leads/{lead_id}/score | Current lead scoring snapshot and `versioned` flag |
| GET | /api/v1/leads/{lead_id}/score-history | Paginated `scoring_history` entries with score differences and rubric metadata |
| POST | /api/v1/leads/{lead_id}/rescore | Staff-only (`Authorization: Bearer WORKFLOW_REVIEWER_TOKEN`) deterministic rescore from stored CRM facts without sending messages |

## Phase 7 guardrails, consent and reliability API

All Phase 7 administrative routes require `Authorization: Bearer WORKFLOW_REVIEWER_TOKEN`.

| Method | Route | Contract |
| --- | --- | --- |
| GET | /api/v1/guardrails/status | Active guardrail policy version, limits, and size caps |
| GET | /api/v1/guardrails/statistics | Counts of opted-out leads, pending reviews, unresolved errors, and risk flags |
| GET | /api/v1/guardrails/events | Paginated sanitized guardrail and consent audit events |
| GET | /api/v1/reliability/status | Retry policy, per-provider circuit breaker states, and unresolved error count |
| GET | /api/v1/errors | Paginated dead-letter error queue records |
| POST | /api/v1/errors/{error_id}/retry | Increment retry counter and record audit entry |
| POST | /api/v1/errors/{error_id}/resolve | Mark error resolved with a bounded resolution note |
| GET | /api/v1/leads/{lead_id}/consent | Current durable consent/opt-out state for a lead |
| POST | /api/v1/leads/{lead_id}/opt-out | Immediately revoke consent, cancel pending outbox messages, and record audit |

## Phase 8 actions, meetings, conversations and messaging API

All Phase 8 endpoints require `Authorization: Bearer WORKFLOW_REVIEWER_TOKEN`.

| Method | Route | Contract |
| --- | --- | --- |
| GET | /api/v1/meetings/availability | Verified available slots (`timezone`, `limit`) |
| GET | /api/v1/meetings | List meetings (`lead_id`, pagination) |
| POST | /api/v1/meetings/request | Request/book a consultation slot (idempotent on `booking_request_id`) |
| GET | /api/v1/meetings/{meeting_id} | Retrieve meeting details |
| POST | /api/v1/meetings/{meeting_id}/confirm | Confirm or reconcile conference status |
| POST | /api/v1/meetings/{meeting_id}/reschedule | Reschedule an existing meeting |
| POST | /api/v1/meetings/{meeting_id}/cancel | Cancel an existing meeting |
| GET | /api/v1/leads/{lead_id}/conversations | List lead conversations |
| GET | /api/v1/conversations/{conversation_id}/messages | List sanitized messages for a conversation |
| POST | /api/v1/conversations/{conversation_id}/reply | Process a customer reply in conversation context |
| GET | /api/v1/messages | List sanitized outbound/inbound messages |
| GET | /api/v1/messages/{message_id} | Retrieve a sanitized message |
| POST | /api/v1/messages/preview | Render and validate an approved template without sending |
| GET | /api/v1/followups | List all scheduled follow-up actions |
| GET | /api/v1/followups/scheduled | List `PENDING` scheduled follow-up reminders |
| POST | /api/v1/followups/{followup_id}/cancel | Cancel pending reminders for the lead |
| GET | /api/v1/integrations/calendar/status | Active calendar provider mode and configuration status |
| GET | /api/v1/integrations/messaging/status | Active messaging provider mode and configuration status |

## Phase 9 human-in-the-loop, representatives, feedback and analytics API

All Phase 9 routes require `Authorization: Bearer WORKFLOW_REVIEWER_TOKEN` and enforce RBAC (`ADMIN`, `SALES_MANAGER`, `SALES_REP`).

| Method | Route | Contract |
| --- | --- | --- |
| GET | /api/v1/handovers | List/filter handover tickets (`status`, `priority`, `assigned_to`, `search`) |
| GET | /api/v1/handovers/{ticket_id} | Retrieve handover ticket and grounded `review_summary` |
| POST | /api/v1/handovers/{ticket_id}/claim | Atomically claim a `PENDING` ticket (optimistic `expected_version`) |
| POST | /api/v1/handovers/{ticket_id}/assign | Assign or reassign ticket (`ADMIN` / `SALES_MANAGER`) |
| POST | /api/v1/handovers/{ticket_id}/accept | Accept assigned ticket |
| POST | /api/v1/handovers/{ticket_id}/review | Submit `APPROVE`, `REJECT`, `EDIT_AND_APPROVE`, `RECLASSIFY`, `REQUEST_INFORMATION`, `MANUAL_TAKEOVER`, `RESUME_AUTOMATION`, `CLOSE_LEAD` |
| POST | /api/v1/handovers/{ticket_id}/takeover | Pause automation and transfer conversation to human |
| POST | /api/v1/handovers/{ticket_id}/resume | Recheck opt-out/guardrails and resume paused LangGraph thread |
| POST | /api/v1/handovers/{ticket_id}/close | Close handover ticket and lead |
| GET | /api/v1/representatives | List sales representatives |
| POST | /api/v1/representatives | Create synthetic/staff representative (`ADMIN`) |
| GET | /api/v1/representatives/{id} | Retrieve representative details |
| PATCH | /api/v1/representatives/{id}/availability | Update `AVAILABLE`/`BUSY`/`OFFLINE` and active flag |
| GET | /api/v1/representatives/{id}/workload | Active ticket count and utilization |
| POST | /api/v1/leads/{lead_id}/feedback | Record human classification feedback and customer outcome |
| GET | /api/v1/leads/{lead_id}/feedback | List feedback entries for a lead |
| GET | /api/v1/feedback/summary | Aggregated AI-human agreement, override, and conversion metrics |
| GET | /api/v1/analytics/handovers | Live handover SLA, takeover, and resolution metrics |
| GET | /api/v1/analytics/representatives | Per-representative active/resolved workload metrics |
| GET | /api/v1/analytics/human-feedback | Human feedback summary metrics |


