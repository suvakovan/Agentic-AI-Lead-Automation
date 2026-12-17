CREATE TABLE IF NOT EXISTS sales_representatives (
    id INTEGER PRIMARY KEY,
    full_name TEXT NOT NULL,
    email TEXT NOT NULL UNIQUE,
    role TEXT NOT NULL,
    department TEXT NOT NULL,
    expertise TEXT NOT NULL,
    availability_status TEXT NOT NULL DEFAULT 'AVAILABLE',
    maximum_active_leads INTEGER NOT NULL DEFAULT 5,
    is_active INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS human_handover_tickets (
    id INTEGER PRIMARY KEY,
    lead_id INTEGER NOT NULL REFERENCES leads(id),
    conversation_id INTEGER REFERENCES conversations(id),
    workflow_thread_id TEXT,
    reason_code TEXT NOT NULL,
    reason_description TEXT NOT NULL,
    priority TEXT NOT NULL,
    status TEXT NOT NULL,
    assigned_to INTEGER REFERENCES sales_representatives(id),
    ai_classification TEXT,
    ai_score INTEGER,
    ai_confidence REAL,
    suggested_action TEXT,
    review_summary TEXT,
    created_at TEXT NOT NULL,
    assigned_at TEXT,
    accepted_at TEXT,
    due_at TEXT NOT NULL,
    resolved_at TEXT,
    resolution_notes TEXT,
    version INTEGER NOT NULL DEFAULT 1,
    updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_handover_lead_status ON human_handover_tickets(lead_id, status);
CREATE INDEX IF NOT EXISTS idx_handover_assigned ON human_handover_tickets(assigned_to, status);
CREATE INDEX IF NOT EXISTS idx_handover_priority ON human_handover_tickets(priority, due_at);

CREATE TABLE IF NOT EXISTS human_review_decisions (
    id INTEGER PRIMARY KEY,
    ticket_id INTEGER NOT NULL REFERENCES human_handover_tickets(id),
    lead_id INTEGER NOT NULL REFERENCES leads(id),
    reviewer_id TEXT NOT NULL,
    decision_type TEXT NOT NULL,
    previous_values TEXT NOT NULL,
    corrected_values TEXT NOT NULL,
    justification TEXT NOT NULL,
    approved_action TEXT,
    idempotency_key TEXT NOT NULL UNIQUE,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_decisions_ticket ON human_review_decisions(ticket_id, id);

CREATE TABLE IF NOT EXISTS lead_feedback (
    id INTEGER PRIMARY KEY,
    lead_id INTEGER NOT NULL REFERENCES leads(id),
    reviewer_id TEXT NOT NULL,
    original_ai_classification TEXT,
    human_classification TEXT NOT NULL,
    original_ai_score INTEGER,
    feedback_type TEXT NOT NULL,
    feedback_reason TEXT NOT NULL,
    customer_outcome TEXT NOT NULL DEFAULT 'UNKNOWN',
    model_version TEXT,
    prompt_version TEXT,
    scoring_version TEXT,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_feedback_lead ON lead_feedback(lead_id, id);

CREATE TABLE IF NOT EXISTS assignment_history (
    id INTEGER PRIMARY KEY,
    lead_id INTEGER NOT NULL REFERENCES leads(id),
    ticket_id INTEGER NOT NULL REFERENCES human_handover_tickets(id),
    previous_owner INTEGER REFERENCES sales_representatives(id),
    new_owner INTEGER REFERENCES sales_representatives(id),
    assigned_by TEXT NOT NULL,
    assignment_reason TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_assign_ticket ON assignment_history(ticket_id, id);

CREATE TABLE IF NOT EXISTS notifications (
    id INTEGER PRIMARY KEY,
    lead_id INTEGER REFERENCES leads(id),
    ticket_id INTEGER REFERENCES human_handover_tickets(id),
    event_type TEXT NOT NULL,
    recipient TEXT NOT NULL,
    message TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'SIMULATED',
    idempotency_key TEXT NOT NULL UNIQUE,
    created_at TEXT NOT NULL
);
