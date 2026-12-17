PRAGMA journal_mode=WAL;
CREATE TABLE IF NOT EXISTS leads(
 id INTEGER PRIMARY KEY, source TEXT NOT NULL, contact TEXT NOT NULL, fields TEXT NOT NULL,
 score TEXT NOT NULL, reason TEXT NOT NULL, confidence REAL NOT NULL, decision TEXT NOT NULL,
 status TEXT NOT NULL, owner TEXT NOT NULL, created TEXT NOT NULL, updated TEXT NOT NULL,
 preference TEXT, outcome TEXT);
CREATE TABLE IF NOT EXISTS aliases(
 kind TEXT, value TEXT, lead INTEGER REFERENCES leads(id), PRIMARY KEY(kind,value));
CREATE TABLE IF NOT EXISTS events(
 event TEXT PRIMARY KEY, fingerprint TEXT NOT NULL, lead INTEGER REFERENCES leads(id), at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS audit(
 id INTEGER PRIMARY KEY, lead INTEGER REFERENCES leads(id), at TEXT, step TEXT, detail TEXT);
CREATE TABLE IF NOT EXISTS outbox(
 id INTEGER PRIMARY KEY, lead INTEGER REFERENCES leads(id), kind TEXT, body TEXT, state TEXT,
 attempts INTEGER DEFAULT 0, created TEXT, UNIQUE(lead,kind));
CREATE TABLE IF NOT EXISTS errors(
 id INTEGER PRIMARY KEY, lead INTEGER REFERENCES leads(id), stage TEXT, attempts INTEGER,
 reason TEXT, at TEXT, resolved INTEGER DEFAULT 0);
