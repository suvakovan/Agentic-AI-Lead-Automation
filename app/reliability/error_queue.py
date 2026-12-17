"""Persistent dead-letter error queue inspection, retry, and safe resolution."""
from sqlite3 import Connection

from app.database import repository as repo


def list_errors(
    db: Connection,
    *,
    resolved: bool | None = None,
    stage: str | None = None,
    limit: int = 50,
    offset: int = 0,
) -> list[dict]:
    clauses = []
    params: list = []
    if resolved is not None:
        clauses.append("resolved=?")
        params.append(int(resolved))
    if stage:
        clauses.append("stage=?")
        params.append(stage)
    where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    rows = db.execute(
        f"SELECT * FROM errors {where} ORDER BY id DESC LIMIT ? OFFSET ?",
        (*params, limit, offset),
    ).fetchall()
    return [dict(r) for r in rows]


def mark_retry(db: Connection, error_id: int) -> dict:
    row = db.execute("SELECT * FROM errors WHERE id=?", (error_id,)).fetchone()
    if row is None:
        raise repo.NotFound("Error record not found")
    if row["resolved"]:
        raise repo.Conflict("Error record is already resolved")
    db.execute(
        "UPDATE errors SET attempts = attempts + 1 WHERE id=?",
        (error_id,),
    )
    if row["lead"] is not None:
        repo.audit(db, row["lead"], "error_retry_requested", error_id=error_id, stage=row["stage"])
    return dict(db.execute("SELECT * FROM errors WHERE id=?", (error_id,)).fetchone())


def resolve_error(db: Connection, error_id: int, *, note: str) -> dict:
    row = db.execute("SELECT * FROM errors WHERE id=?", (error_id,)).fetchone()
    if row is None:
        raise repo.NotFound("Error record not found")
    db.execute("UPDATE errors SET resolved=1 WHERE id=?", (error_id,))
    if row["lead"] is not None:
        repo.audit(
            db,
            row["lead"],
            "error_resolved",
            error_id=error_id,
            stage=row["stage"],
            note=note[:200],
        )
    return dict(db.execute("SELECT * FROM errors WHERE id=?", (error_id,)).fetchone())
