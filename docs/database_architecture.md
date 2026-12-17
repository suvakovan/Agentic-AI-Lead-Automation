# CRM database architecture

The local CRM uses a single file-backed SQLite database. It accepts synthetic data only. See the [schema and ERD](database_schema.md) and [HTTP contract](api_documentation.md).

## Responsibilities

- `app/database/connection.py` opens connections, enables foreign keys and WAL, runs migrations and provides consistent read snapshots.
- `app/database/repository.py` owns identity resolution, event snapshots, qualification and score updates, transitions, reviews, activity, delivery records and errors.
- `app/database/queries.py` serves read-only views for the API and dashboard statistics. The HTTP layer validates requests and responses. SQL parameters carry user inputs. Dynamic SQL fragments come from fixed internal choices.
- `app/engine.py` owns CRM transaction retries, state enforcement and outbox handling. The compiled LangGraph is the event orchestrator and calls the engine with a stable event reference.

## Transaction boundaries and recovery

Each ingest, meeting request and reviewer action opens its own connection and takes a SQLite write reservation with `BEGIN IMMEDIATE`. A successful call commits its related writes together. Exceptions roll back the transaction and the connection closes. Multiple reads for a lead or a page and its count share one snapshot. WAL allows readers during a writer. SQLite still permits only one writer at a time.

Qualification and validation precede the CRM write transaction. The commit rechecks event identity, current consent and lead state before writing the receipt and projecting conversation and review records. Optional delivery and calendar paths can call providers from a write operation. Production external effects need a separate durable delivery worker and reconciliation.

Operational failures retry with exponential delay, up to `MAX_RETRY_ATTEMPTS` including the first attempt. An exhausted storage write appends a flushed JSON line to `<database>.queue`. It includes a random error ID, UTC time, stage, hashed reference, attempt count, exception class and unresolved flag. The API returns 503. If the sidecar is unavailable too, the caller must retry at source. The sidecar holds no payload or credentials. It is separate from the SQL error list and does not automatically replay work. Restore the CRM and retry the original event ID from the source.

## Identity resolution

1. Validate the envelope and normalize supported identifiers. Email is trimmed and lowercased. Indian mobile numbers use +91 and ten digits. Instagram handles lose the leading @ and are lowercased. Literal email and mobile matches in text can supply missing envelope fields.
2. Look up each (kind, value) in the unique aliases index. Names never identify a customer. Without an identifier, create an independent lead and use the existing no-contact policy.
3. A single compatible match adds missing aliases and preserves prior contact details. Non-null qualification facts update the CRM profile. Existing scoring still uses the current extraction and established clarification rules. The first source remains on the lead. Each accepted event preserves its interaction source.
4. If identifiers disagree, leave aliases unchanged. Flag affected active leads for review and associate the disputed event with the lowest matching ID for stable replay. Keep already assigned reviews assigned. Closed and opted-out records retain their terminal protections. An explicit opt-out suppresses the matched records.

## Idempotency and audit

The event key is SHA-256 of the source, a colon and its external ID. Phase 3 fingerprints the validated envelope, including source metadata and structured answers. Older events retain their normalized lead fingerprints. Equivalent retries return the recorded snapshot with `duplicate=replay`. The event stores the lead state and audit/outbox high-water marks so later updates cannot change the original response. A different fingerprint returns 409. Read the lead endpoint for its current state, especially after an opt-out. See [webhook architecture](webhook_architecture.md).

The unique outbox key is scoped to lead and template kind. Conversation reply events and meeting requests use separate idempotency references. The simulated calendar persists a local booking. A live booking requires a verified conference URL to be confirmed. Only approved content can be sent by the workflow. Status checks and SQLite triggers suppress delivery for opted-out leads.

The activity log includes creation, capture, qualification, state changes, scoring, handovers, actions, booking, errors and feedback decisions. Extraction entries carry a sanitized input fingerprint and length, masked validated output, provider, model, prompt, token usage, estimated USD, latency in milliseconds, confidence and final decision. Replay and policy calls cost zero. Missing live rates or usage give a null estimate. The existing HTTPX adapter is identified as such. No live inference was added.

## Migration and recovery on Windows

Run from the repository root. Stop older API workers before upgrading. Verify `DATABASE_PATH` or the higher-priority `RELAY_DB`. The parent directory must exist. For an existing file, make a consistent backup with SQLite's backup API before deployment. The command creates a new timestamped file alongside the configured CRM.

~~~powershell
@'
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
import sqlite3
from app.config import load_settings
source = Path(load_settings().database_path).resolve()
stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
target = source.with_name(source.name + "." + stamp + ".bak")
with closing(sqlite3.connect(source.as_uri() + "?mode=ro", uri=True)) as db:
    with closing(sqlite3.connect(target)) as backup:
        db.backup(backup)
        assert backup.execute("PRAGMA quick_check").fetchone()[0] == "ok"
'@ | .\.venv\Scripts\python.exe -
~~~

Initialize a new database or upgrade in place with the same command.

~~~powershell
.\.venv\Scripts\python.exe -m app.database.connection
.\.venv\Scripts\python.exe -m pytest -q
~~~

Engine startup performs the same check. The baseline schema in `app/database.sql` is retained for new and unversioned installations. Version 0 or 1 receives the additive `app/database/v2.sql` migration. DDL and backfills run under a write reservation, then foreign key and quick checks run before setting `PRAGMA user_version=2`. Failures roll back schema and data changes. Newer versions are rejected. Version 2 can be reopened repeatedly.

Legacy captures recover their source from the matching audit entry when available. Otherwise the lead's initial source is used. Legacy outbox channels use the initial source and unknown delivery times stay null. Historical reviews use the last known update time. A legacy event lacks an original result, so its first replay freezes the then-current snapshot. Earlier historical output cannot be reconstructed exactly.

On failure, keep the affected file and its WAL sidecars together. Investigate missing directories, permissions and legacy integrity before retrying. For recovery, point the matching application version at a separate verified backup copy. Do not replace a database underneath a running worker.

## Production boundary

The development server is loopback-only and unauthenticated. Before shared deployment, authenticate users, enforce per-record authorization and reviewer roles, verify provider webhook signatures and freshness, require TLS, limit requests, protect backups and define retention and erasure rules. The CRM and replay snapshots contain synthetic contact data in plaintext. Restrict filesystem permissions. Keep credentials out of model identifiers, feedback and logs.
