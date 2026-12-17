# Intake normalization and validation

## Accepted envelopes

Both JSON objects use strict Pydantic models. Unexpected fields, including score, owner, next action and CRM status, fail validation. Event IDs are required strings of 1–100 characters after trimming, with no internal whitespace or invisible formatting. Messages must contain visible content and have at most 4,000 Unicode code points.

| Envelope | Required | Optional |
| --- | --- | --- |
| Instagram | `mid`, `sender`, `text`. Direct messages and comments require `sender.username` | Sender name, email and phone. A lead form can omit username and supply structured answers in `form` |
| Website | `submission_id`, `form.message` | Name, email, phone and structured answers inside `form` |

Instagram message types are `direct_message` (default), `dm`, `comment` and `lead_form`. Website types are `contact_form` (default), `consultation_request` and `service_enquiry`. Use the top-level `message_type`. Website also accepts `form_type` as an alias.

Both accept an optional ISO 8601 `timestamp` with a UTC offset and optional `metadata` containing only `campaign_id`, `form_id` and `post_id`. Omit unknown answers or send null. Structured form answers include company, location, service, budget_inr (alias budget), timeline_days and a free-text timeline. Budget is an integer from 0 through 1,000,000,000 INR. Timeline days is an integer from 0 through 3,650. Short text fields have a 100-character limit. These statements do not directly set qualification, scoring, ownership or routing.

## Canonical Lead

| Field | Meaning |
| --- | --- |
| `key`, `source`, `message_type` | Source-scoped event ID, channel and canonical interaction type |
| `name`, `email`, `phone`, `handle` | Customer identity. Missing values remain null |
| `provided` | Structured customer statements, independent of the extracted Facts model |
| `original_text` | Original message retained in memory and excluded from normal serialization |
| `text` | Cleaned multilingual text for the existing workflow |
| `received_at` | Server receipt time, timezone-aware UTC, persisted as events.at |
| `source_timestamp`, `metadata` | Optional source time converted to UTC and permitted reference IDs |

## Cleaning and matching rules

- Normalize message text to NFC, unify line endings and trim surrounding whitespace. Keep internal spacing, tabs, line breaks, Indic joiners, emoji sequences and variation selectors. Strip other invisible controls and format characters. Screening uses a separate compatibility-normalized copy with joiners removed so hidden characters cannot split opt-out phrases.
- Preserve English, Hindi, Hinglish, Tamil, Tanglish and mixed-language text. There is no translation. The existing offline parser has limited language coverage, so unfamiliar text may reach review.
- Trim and lowercase email addresses. Validate local-part structure and domain labels. Preserve plus tags. The supported subset uses a conventional dotted ASCII domain.
- Indian mobile numbers start with 6–9 and contain ten digits. Supported prefixes are +91, 91 and a single domestic 0. Spaces and hyphens are accepted between digits. Store the normalized +91 number.
- Trim Instagram usernames, remove the optional leading @ and lowercase the result. Allow 1–30 ASCII letters, digits, underscores and periods, with no leading, trailing or consecutive periods.
- Explicit contact fields take precedence. A single distinct valid email or mobile literal can supply a missing contact from the message. Multiple different candidates of the same kind remain unassigned. Contact detection uses patterns and can misinterpret numeric prose. Never use a name as an identity key.
- CRM deduplication preserves known contacts and prior source history. Conflicting identifiers trigger the existing review path. No raw message or contact value is included in application request logs.

The SQLite file can still contain synthetic contact details, customer-provided answers and historical response snapshots. Restrict filesystem access and never put real credentials in samples.
