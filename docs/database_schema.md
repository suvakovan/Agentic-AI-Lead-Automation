# SQLite CRM schema, version 7

## Entity relationship diagram

```mermaid
erDiagram
    leads ||--o{ aliases : identifies
    leads ||--o{ events : receives
    leads ||--o{ audit : records
    leads ||--o{ outbox : queues
    leads o|--o{ errors : encounters
    leads ||--o| reviews : requires
    leads ||--o{ scoring_history : evaluates
    leads ||--o{ conversations : receives
    leads ||--o{ meetings : books
    leads ||--o{ scheduled_actions : schedules
    leads ||--o{ messages : stores
    conversations o|--o{ messages : contains
    meetings o|--o{ conversations : active_booking
    leads ||--o{ human_handover_tickets : escalates
    sales_representatives o|--o{ human_handover_tickets : owns
    human_handover_tickets ||--o{ human_review_decisions : records
    human_handover_tickets ||--o{ assignment_history : assigns
    human_handover_tickets o|--o{ notifications : reports
    leads ||--o{ lead_feedback : receives
    leads {
        int id PK
        text source
        text contact
        text fields
        text score
        int points
        text decision
        text status
        int opted_out
    }
    aliases {
        text kind PK
        text value PK
        int lead FK
    }
    events {
        text event PK
        int lead FK
        text fingerprint
        text source
        text status
        text result
    }
    audit {
        int id PK
        int lead FK
        text step
        text detail
    }
    outbox {
        int id PK
        int lead FK
        text idempotency_key UK
        text channel
        text state
    }
    errors {
        int id PK
        int lead FK
        text stage
        int resolved
    }
    reviews {
        int lead PK,FK
        text status
        text reviewer
        text decision
    }
```

## Data dictionary

All service timestamps are UTC ISO 8601. Foreign keys point to `leads.id`. The service never deletes or resets the CRM during startup.

| Table | Stored values and invariants |
| --- | --- |
| `leads` | Integer id and original source. JSON contact holds name, email, phone and handle. JSON fields hold company, location, need, budget_inr, timeline_days, role, intent and risk. The score column is the Hot/Warm/Cold tier. Generated points read the existing decision JSON, which also carries scoring signals, route, flag and questions. Reason, confidence, owner, status, created, updated, preference and outcome remain available. Generated opted_out reflects the terminal status. |
| `aliases` | Composite primary key (kind, value) and owning lead. Supported kinds are email, phone and handle. |
| `events` | Hashed event primary key, payload fingerprint, lead, received time at, source, status and replay result JSON. Processing becomes processed or conflict within a transaction. Uncommitted work is rolled back. |
| `audit` | Integer id, lead, UTC time, step and JSON detail. The extraction step stores a sanitized input digest, validated output, decision and model/prompt metadata. Conversation text is separately masked in `messages`. |
| `outbox` | Integer id, lead, kind, approved body, channel, state, attempts, created, delivered_at and generated idempotency_key. The direct assessment path logs simulated outcomes. Optional WhatsApp delivery also records provider metadata in audit. |
| `errors` | Integer id, optional lead, stage, attempts, sanitized reason, at, resolved and resolved_at. Error and message responses derive retries as max(0, attempts minus 1). |
| `reviews` | One review per lead under the current terminal state machine. Lead is both primary key and foreign key. Reason code, reviewer, status, decision, feedback, created and resolved_at. Status is open, assigned, resolved or cancelled. Decisions are Qualified, Unqualified or Unsafe. Opting out cancels an open or assigned review. |
| `inference_claims` | Durable inference work claims used during recovery. |
| `scoring_history` | Versioned score snapshots unique by lead and event. |
| `conversations`, `messages` | Channel, state, pending response, masked transcript and unique reply/receipt keys. |
| `meetings`, `scheduled_actions` | Slot, execution mode, provider status and unique business action references. |
| `human_handover_tickets`, `human_review_decisions` | Review queue, optimistic version, assignee, decision history and idempotency. |
| `sales_representatives`, `assignment_history`, `notifications`, `lead_feedback` | Staff roster, ownership changes, durable notifications and correction evidence. |

Migration v7 preserves rows while rebuilding the channel constraints and indexes on events and outbox for WhatsApp support. LangGraph checkpoint and optional n8n receipt storage use companion files. Back up the CRM and its companion files before migrating a working database.

## Indexes and constraints

- `leads_recent`, `leads_tier` and `leads_status` support stable ordering and queue filters. Write triggers check JSON validity, tier and confidence. Pydantic validates the domain data.
- The aliases primary key enforces global ownership for each identifier. `aliases_lead` supports reverse lookup.
- The events primary key enforces replay uniqueness. `events_lead_source` and `events_source_lead` support channel lookups in either direction.
- `audit_lead_order` and `audit_step` support history reads and extraction analysis.
- UNIQUE(lead, kind), `outbox_key` and `outbox_lead_order` prevent duplicate templates and support ordered retrieval. Triggers reject sends after opt-out and attempts to undo opt-out.
- `errors_lead`, `errors_pending` and `reviews_status` support reviewer and error queues. Review constraints enforce assignment and resolution metadata.

Substring search scans the relevant JSON fields. The current workload is a local synthetic assessment. No full-text index or extra database server is required.

## Workflow names

| Logical state | Stored status |
| --- | --- |
| NEW | New |
| QUALIFYING | Qualifying |
| SCORED | Scored |
| FOLLOW_UP_SENT | Followed up |
| MEETING_INVITED | Invited |
| MEETING_REQUESTED | Time requested |
| HUMAN_REVIEW | Review |
| ASSIGNED | Assigned |
| PARKED | Parked |
| CLOSED | Closed |
| OPTED_OUT | Opted out |

The transition map in `app/database/repository.py` is enforced by `move()`. Requalification, scheduling, human decisions and suppression retain the original transition rules. Unknown or invalid transitions are rejected before updating the lead.
