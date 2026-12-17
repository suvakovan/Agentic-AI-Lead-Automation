CREATE TABLE IF NOT EXISTS meetings (
    id INTEGER PRIMARY KEY,
    lead_id INTEGER NOT NULL REFERENCES leads(id),
    booking_request_id TEXT NOT NULL UNIQUE,
    provider TEXT NOT NULL,
    execution_mode TEXT NOT NULL,
    title TEXT NOT NULL,
    start_at TEXT NOT NULL,
    end_at TEXT NOT NULL,
    timezone TEXT NOT NULL,
    status TEXT NOT NULL,
    calendar_event_ref TEXT,
    conference_request_ref TEXT,
    meeting_url TEXT,
    cancellation_reason TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_meetings_lead ON meetings(lead_id, id);
CREATE INDEX IF NOT EXISTS idx_meetings_window ON meetings(start_at, end_at, status);

CREATE TABLE IF NOT EXISTS conversations (
    id INTEGER PRIMARY KEY,
    lead_id INTEGER NOT NULL REFERENCES leads(id),
    channel TEXT NOT NULL,
    state TEXT NOT NULL,
    last_customer_at TEXT,
    last_system_at TEXT,
    pending_response_type TEXT,
    active_booking_id INTEGER REFERENCES meetings(id),
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_conversations_lead ON conversations(lead_id, id);

CREATE TABLE IF NOT EXISTS messages (
    id INTEGER PRIMARY KEY,
    conversation_id INTEGER REFERENCES conversations(id),
    lead_id INTEGER NOT NULL REFERENCES leads(id),
    direction TEXT NOT NULL,
    channel TEXT NOT NULL,
    template_id TEXT,
    template_version TEXT,
    content TEXT NOT NULL,
    delivery_status TEXT NOT NULL,
    provider_ref TEXT,
    idempotency_key TEXT NOT NULL UNIQUE,
    attempt_count INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_messages_lead ON messages(lead_id, id);

CREATE TABLE IF NOT EXISTS scheduled_actions (
    id INTEGER PRIMARY KEY,
    lead_id INTEGER NOT NULL REFERENCES leads(id),
    action_type TEXT NOT NULL,
    scheduled_at TEXT NOT NULL,
    status TEXT NOT NULL,
    retry_count INTEGER NOT NULL DEFAULT 0,
    idempotency_key TEXT NOT NULL UNIQUE,
    cancellation_reason TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_scheduled_due ON scheduled_actions(status, scheduled_at);
