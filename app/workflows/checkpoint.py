"""Local event ownership, checkpoint sessions and bounded audit traces."""
import json
import os
import sqlite3
import time
from contextlib import closing, contextmanager
from pathlib import Path
from uuid import uuid4

from langgraph.checkpoint.serde.jsonplus import JsonPlusSerializer
from langgraph.checkpoint.sqlite import SqliteSaver

from app.database.repository import Conflict, Offline, now


class Checkpoints:
    def __init__(self, crm_path: str):
        self.path = Path(crm_path + ".workflow.sqlite")
        self.locks = Path(str(self.path) + ".locks")
        self.locks.mkdir(exist_ok=True)
        with self.connection() as db:
            db.executescript("""
                PRAGMA journal_mode=WAL;
                CREATE TABLE IF NOT EXISTS runs(
                    event TEXT PRIMARY KEY, fingerprint TEXT NOT NULL, workflow TEXT UNIQUE NOT NULL,
                    thread TEXT UNIQUE NOT NULL, correlation TEXT NOT NULL, started TEXT NOT NULL,
                    attempts INTEGER NOT NULL DEFAULT 0, attempt_limit INTEGER NOT NULL,
                    last_error TEXT, failed_node TEXT);
                CREATE TABLE IF NOT EXISTS trace(
                    workflow TEXT NOT NULL, node TEXT NOT NULL, data TEXT NOT NULL,
                    UNIQUE(workflow,node));
            """)

    @contextmanager
    def connection(self):
        with closing(sqlite3.connect(self.path, timeout=10, check_same_thread=False)) as db, db:
            db.row_factory = sqlite3.Row
            yield db

    @contextmanager
    def saver(self):
        with self.connection() as db:
            saver = SqliteSaver(db, serde=JsonPlusSerializer(allowed_msgpack_modules=[]))
            saver.setup()
            yield saver

    @contextmanager
    def ownership(self, event: str):
        # Separate events must not queue behind an unrelated provider call,
        # especially when the new event withdraws consent. Do not unlink a
        # live lock file since another worker may already have it open.
        if len(event) != 64 or any(c not in "0123456789abcdef" for c in event):
            raise ValueError("Expected an event digest")
        with (self.locks / event).open("a+b") as handle:
            deadline = time.monotonic() + 30
            while True:
                try:
                    handle.seek(0)
                    if os.name == "nt":
                        import msvcrt
                        msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
                    else:
                        import fcntl
                        fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    break
                except OSError:
                    if time.monotonic() >= deadline:
                        raise Offline("Workflow busy. Retry the same event.") from None
                    time.sleep(.05)
            yield

    def reserve(self, event, fingerprint, correlation, limit):
        with self.connection() as db:
            db.execute("INSERT INTO runs(event,fingerprint,workflow,thread,correlation,started,attempt_limit)"
                       " VALUES(?,?,?,?,?,?,?) ON CONFLICT(event) DO NOTHING",
                       (event, fingerprint, str(uuid4()), str(uuid4()), correlation, now(), limit))
            row = dict(db.execute("SELECT * FROM runs WHERE event=?", (event,)).fetchone())
            if row["fingerprint"] != fingerprint:
                raise Conflict("Event ID reused for a different payload")
            return row

    def lookup(self, workflow):
        with self.connection() as db:
            row = db.execute("SELECT * FROM runs WHERE workflow=?", (workflow,)).fetchone()
            if row is None:
                raise KeyError("Workflow not found")
            return dict(row)

    def reserve_reference(self, event: str) -> str | None:
        with self.connection() as db:
            row = db.execute("SELECT workflow FROM runs WHERE event=?", (event,)).fetchone()
            return row[0] if row else None

    def charge(self, workflow):
        with self.connection() as db:
            return db.execute("UPDATE runs SET attempts=attempts+1 WHERE workflow=? "
                              "AND attempts<attempt_limit", (workflow,)).rowcount == 1

    def trace(self, workflow, node, details):
        with self.connection() as db:
            previous = db.execute(
                "SELECT data FROM trace WHERE workflow=? AND node=?", (workflow, node)
            ).fetchone()
            old = json.loads(previous[0]) if previous else {}
            if old.get("result") == "paused":
                details["paused_at"] = old["ended_at"]
            elif old.get("paused_at"):
                details["paused_at"] = old["paused_at"]
            details["failures"] = old.get("failures", 0) + (details["result"] == "failed")
            details["first_error"] = old.get("first_error") or details.get("error_category")
            details["resolved"] = bool(details["failures"] and details["result"] != "failed")
            db.execute("INSERT INTO trace VALUES(?,?,?) ON CONFLICT(workflow,node) "
                       "DO UPDATE SET data=excluded.data", (workflow,node,json.dumps(details)))
            if details["result"] == "failed":
                db.execute("UPDATE runs SET last_error=?,failed_node=? WHERE workflow=?",
                           (details["error_category"],node,workflow))

    def clear_error(self, workflow):
        with self.connection() as db:
            db.execute("UPDATE runs SET last_error=NULL,failed_node=NULL WHERE workflow=?", (workflow,))

    def history(self, workflow):
        with self.connection() as db:
            return [json.loads(row[0]) for row in db.execute(
                "SELECT data FROM trace WHERE workflow=? ORDER BY rowid", (workflow,))]

    def healthy(self) -> bool:
        try:
            uri = self.path.resolve().as_uri() + "?mode=rw"
            with closing(sqlite3.connect(uri, uri=True, timeout=1)) as db:
                db.execute("SELECT workflow FROM runs LIMIT 0")
                return db.execute("PRAGMA quick_check").fetchone()[0] == "ok"
        except sqlite3.Error:
            return False

    def flush(self) -> None:
        if self.path.exists():
            with self.connection() as db:
                db.execute("PRAGMA wal_checkpoint(PASSIVE)")

