"""SQLite connection policy and transactional, forward-only schema upgrades."""

import sqlite3
from contextlib import closing, contextmanager
from pathlib import Path
from typing import Iterator

from app.config import load_settings

VERSION = 7
HERE = Path(__file__).resolve().parent


def connect(path: str | Path, *, create: bool = False) -> sqlite3.Connection:
    mode = "rwc" if create else "rw"
    uri = Path(path).resolve().as_uri() + "?mode=" + mode
    db = sqlite3.connect(uri, uri=True, timeout=8)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys=ON")
    return db


def _apply(db: sqlite3.Connection, script: Path) -> None:
    # executescript would commit the active transaction before running the DDL.
    sql = ""
    for line in script.read_text(encoding="utf8").splitlines(keepends=True):
        sql += line
        if sqlite3.complete_statement(sql):
            if not sql.strip().upper().startswith("PRAGMA JOURNAL_MODE"):
                db.execute(sql)
            sql = ""
    if sql.strip():
        raise ValueError("Incomplete migration statement")


def initialize(path: str | Path) -> None:
    with closing(connect(path, create=True)) as db, db:
        if db.execute("PRAGMA user_version").fetchone()[0] > VERSION:
            raise RuntimeError("Database requires a newer application version")
        if db.execute("PRAGMA journal_mode=WAL").fetchone()[0] != "wal":
            raise RuntimeError("SQLite WAL mode unavailable")
        db.execute("BEGIN IMMEDIATE")
        version = db.execute("PRAGMA user_version").fetchone()[0]
        if version > VERSION:
            raise RuntimeError("Database requires a newer application version")
        if version < 2:
            _apply(db, HERE.parent / "database.sql")
            _apply(db, HERE / "v2.sql")
        if version < 3:
            _apply(db, HERE / "v3.sql")
        if version < 4:
            _apply(db, HERE / "v4.sql")
        if version < 5:
            _apply(db, HERE / "v5.sql")
        if version < 6:
            _apply(db, HERE / "v6.sql")
        if version < 7:
            _apply(db, HERE / "v7.sql")
            if db.execute("PRAGMA foreign_key_check").fetchone():
                raise sqlite3.IntegrityError("Invalid foreign key in legacy CRM")
            if db.execute("PRAGMA quick_check").fetchone()[0] != "ok":
                raise sqlite3.IntegrityError("SQLite integrity check failed")
            db.execute("PRAGMA user_version=7")


@contextmanager
def read_transaction(path: str | Path) -> Iterator[sqlite3.Connection]:
    """Give multi-query snapshots a consistent view, even during concurrent writes."""
    with closing(connect(path)) as db, db:
        db.execute("PRAGMA query_only=ON")
        db.execute("BEGIN")
        yield db


if __name__ == "__main__":
    initialize(load_settings().database_path)
    print(f"CRM ready at schema version {VERSION}.")
