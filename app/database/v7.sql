-- Extend channel/source CHECK constraints on events and outbox to support WhatsApp.
DROP TRIGGER IF EXISTS suppress_outbox;
DROP TRIGGER IF EXISTS suppress_delivery;

CREATE TABLE events_v7 (
    event TEXT PRIMARY KEY,
    fingerprint TEXT NOT NULL,
    lead INTEGER REFERENCES leads(id),
    at TEXT NOT NULL,
    source TEXT CHECK(source IN ('instagram','website','whatsapp')),
    status TEXT NOT NULL DEFAULT 'processed' CHECK(status IN ('processing','processed','conflict')),
    result TEXT CHECK(result IS NULL OR json_valid(result))
);
INSERT INTO events_v7(event, fingerprint, lead, at, source, status, result)
SELECT event, fingerprint, lead, at, source, status, result FROM events;
DROP TABLE events;
ALTER TABLE events_v7 RENAME TO events;
CREATE INDEX events_lead_source ON events(lead, source);
CREATE INDEX events_source_lead ON events(source, lead);

CREATE TABLE outbox_v7 (
    id INTEGER PRIMARY KEY,
    lead INTEGER REFERENCES leads(id),
    kind TEXT,
    body TEXT,
    state TEXT,
    attempts INTEGER DEFAULT 0,
    created TEXT,
    channel TEXT CHECK(channel IN ('instagram','website','whatsapp')),
    delivered_at TEXT,
    idempotency_key TEXT GENERATED ALWAYS AS ('lead:' || lead || ':' || kind) VIRTUAL,
    UNIQUE(lead, kind)
);
INSERT INTO outbox_v7(id, lead, kind, body, state, attempts, created, channel, delivered_at)
SELECT id, lead, kind, body, state, attempts, created, channel, delivered_at FROM outbox;
DROP TABLE outbox;
ALTER TABLE outbox_v7 RENAME TO outbox;
CREATE UNIQUE INDEX outbox_key ON outbox(idempotency_key);
CREATE INDEX outbox_lead_order ON outbox(lead, id);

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
