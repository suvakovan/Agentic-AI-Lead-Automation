-- Additive migration from the unversioned Phase 1 schema.
ALTER TABLE leads ADD COLUMN points INTEGER GENERATED ALWAYS AS
    (coalesce(json_extract(decision, '$.points'), 0)) VIRTUAL;
ALTER TABLE leads ADD COLUMN opted_out INTEGER GENERATED ALWAYS AS
    (status = 'Opted out') VIRTUAL;

ALTER TABLE events ADD COLUMN source TEXT CHECK(source IN ('instagram','website'));
ALTER TABLE events ADD COLUMN status TEXT NOT NULL DEFAULT 'processed'
    CHECK(status IN ('processing','processed','conflict'));
ALTER TABLE events ADD COLUMN result TEXT CHECK(result IS NULL OR json_valid(result));
UPDATE events SET source = coalesce(
    (SELECT json_extract(detail, '$.source') FROM audit
     WHERE audit.lead = events.lead AND step = 'capture'
       AND json_extract(detail, '$.event') = substr(events.event, 1, 12)
     ORDER BY audit.id LIMIT 1),
    (SELECT source FROM leads WHERE id = events.lead)
);

ALTER TABLE outbox ADD COLUMN channel TEXT CHECK(channel IN ('instagram','website'));
ALTER TABLE outbox ADD COLUMN delivered_at TEXT;
ALTER TABLE outbox ADD COLUMN idempotency_key TEXT GENERATED ALWAYS AS
    ('lead:' || lead || ':' || kind) VIRTUAL;
UPDATE outbox SET channel = (SELECT source FROM leads WHERE id = outbox.lead);
ALTER TABLE errors ADD COLUMN resolved_at TEXT;

CREATE TABLE reviews (
    lead INTEGER PRIMARY KEY REFERENCES leads(id),
    reason TEXT NOT NULL,
    reviewer TEXT,
    status TEXT NOT NULL CHECK(status IN ('open','assigned','resolved','cancelled')),
    decision TEXT CHECK(decision IN ('Qualified','Unqualified','Unsafe')),
    feedback TEXT,
    created TEXT NOT NULL,
    resolved_at TEXT,
    CHECK(status <> 'assigned' OR reviewer IS NOT NULL),
    CHECK(status <> 'resolved' OR (decision IS NOT NULL AND resolved_at IS NOT NULL))
);
INSERT INTO reviews(lead, reason, reviewer, status, decision, created, resolved_at)
SELECT id, coalesce(json_extract(decision,'$.flag'), 'manual'),
       CASE WHEN status <> 'Review' THEN owner END,
       CASE status WHEN 'Review' THEN 'open' WHEN 'Assigned' THEN 'assigned'
            ELSE 'resolved' END,
       outcome, updated, CASE WHEN status='Closed' THEN updated END
FROM leads WHERE status IN ('Review','Assigned','Closed');

CREATE INDEX leads_recent ON leads(updated DESC, id DESC);
CREATE INDEX leads_tier ON leads(score, updated DESC, id DESC);
CREATE INDEX leads_status ON leads(status, updated DESC, id DESC);
CREATE INDEX aliases_lead ON aliases(lead);
CREATE INDEX events_lead_source ON events(lead, source);
CREATE INDEX events_source_lead ON events(source, lead);
CREATE INDEX audit_lead_order ON audit(lead, id);
CREATE INDEX audit_step ON audit(step, lead, id);
CREATE UNIQUE INDEX outbox_key ON outbox(idempotency_key);
CREATE INDEX outbox_lead_order ON outbox(lead, id);
CREATE INDEX errors_lead ON errors(lead);
CREATE INDEX errors_pending ON errors(resolved, id);
CREATE INDEX reviews_status ON reviews(status, created, lead);

CREATE TRIGGER protect_opt_out BEFORE UPDATE OF status ON leads
WHEN OLD.status = 'Opted out' AND NEW.status <> OLD.status
BEGIN
    SELECT RAISE(ABORT, 'Opt-out is terminal');
END;
CREATE TRIGGER suppress_outbox BEFORE INSERT ON outbox
WHEN (SELECT opted_out FROM leads WHERE id=NEW.lead)
BEGIN
    SELECT RAISE(ABORT, 'Suppressed lead');
END;
CREATE TRIGGER suppress_delivery BEFORE UPDATE OF state ON outbox
WHEN NEW.state = 'logged' AND (SELECT opted_out FROM leads WHERE id=NEW.lead)
BEGIN
    SELECT RAISE(ABORT, 'Suppressed lead');
END;
CREATE TRIGGER validate_lead_insert BEFORE INSERT ON leads
WHEN NEW.score NOT IN ('Hot','Warm','Cold') OR NEW.confidence NOT BETWEEN 0 AND 1
     OR NOT json_valid(NEW.fields) OR NOT json_valid(NEW.contact)
     OR NOT json_valid(NEW.decision)
BEGIN
    SELECT RAISE(ABORT, 'Invalid lead data');
END;
CREATE TRIGGER validate_lead_update BEFORE UPDATE ON leads
WHEN NEW.score NOT IN ('Hot','Warm','Cold') OR NEW.confidence NOT BETWEEN 0 AND 1
     OR NOT json_valid(NEW.fields) OR NOT json_valid(NEW.contact)
     OR NOT json_valid(NEW.decision)
BEGIN
    SELECT RAISE(ABORT, 'Invalid lead data');
END;
