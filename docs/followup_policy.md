# Follow-up & Reminder Policy (Phase 8)

- **Initial Follow-up:** Sent to eligible Warm leads after qualification (`warm_followup`).
- **Scheduled Reminder:** One optional reminder scheduled after `FOLLOWUP_REMINDER_HOURS=24` (`MAX_FOLLOWUP_REMINDERS=1`) in SQLite `scheduled_actions`.
- **Automatic Cancellation:** Pending reminders are immediately cancelled when the customer replies, upgrades to Hot, escalates to human review, or opts out.
- **Rate Limits:** Reuses Phase 7 durable caps (`max_messages_per_lead=3`, `max_marketing_followups_per_24h=1`).
