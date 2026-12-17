CREATE TABLE IF NOT EXISTS scoring_history (
    id INTEGER PRIMARY KEY,
    lead INTEGER NOT NULL REFERENCES leads(id),
    event TEXT NOT NULL,
    workflow TEXT,
    at TEXT NOT NULL,
    previous_points INTEGER NOT NULL,
    previous_tier TEXT NOT NULL,
    result TEXT NOT NULL CHECK(json_valid(result)),
    UNIQUE(lead,event)
);
CREATE INDEX IF NOT EXISTS scoring_history_lead ON scoring_history(lead,id);
