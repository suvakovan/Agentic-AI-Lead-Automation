CREATE TABLE IF NOT EXISTS inference_claims (
    event TEXT PRIMARY KEY NOT NULL,
    fingerprint TEXT NOT NULL,
    token TEXT NOT NULL,
    expires REAL NOT NULL
);
