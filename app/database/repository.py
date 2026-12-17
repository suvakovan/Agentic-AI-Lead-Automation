"""CRM operations within the caller's SQLite transaction."""

import json
from datetime import datetime, timezone
from sqlite3 import Connection
from typing import Any

from app.schema import Facts, Lead
from app.utils.normalization import mask_disclosed_values

Record = dict[str, Any]


class NotFound(KeyError):
    """A requested CRM resource does not exist."""


class Conflict(Exception):
    """A business invariant prevents this operation."""


class Offline(Exception):
    """The storage layer is unavailable."""


TRANSITIONS = {
    "New": {"Qualifying"},
    "Qualifying": {"Scored"},
    "Scored": {"Invited", "Followed up", "Parked", "Review", "Opted out"},
    "Invited": {"Qualifying", "Time requested", "Review", "Opted out"},
    "Time requested": {"Review", "Opted out"},
    "Followed up": {"Qualifying", "Review", "Opted out"},
    "Parked": {"Qualifying", "Review", "Opted out"},
    "Review": {"Assigned", "Opted out"},
    "Assigned": {"Closed", "Opted out"},
    "Closed": {"Opted out"},
    "Opted out": set(),
}


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


def pack(obj: Any) -> str:
    return json.dumps(obj, ensure_ascii=False, sort_keys=True)


def audit(db: Connection, lid: int, step: str, **details: Any) -> None:
    db.execute(
        "INSERT INTO audit(lead,at,step,detail) VALUES(?,?,?,?)",
        (lid, now(), step, pack(details)),
    )


def lead_row(db: Connection, lid: int) -> Record:
    row = db.execute("SELECT * FROM leads WHERE id=?", (lid,)).fetchone()
    if row is None:
        raise KeyError("Lead not found")
    result = dict(row)
    for field in ("decision", "fields", "contact"):
        result[field] = mask_disclosed_values(json.loads(result[field]))
    result["opted_out"] = bool(result["opted_out"])
    return result


def history(db: Connection, lid: int, limit: int = -1, offset: int = 0,
            through: int = -1) -> list[Record]:
    rows = db.execute(
        """SELECT at,step,detail FROM audit WHERE lead=? AND (?=-1 OR id<=?)
           ORDER BY id LIMIT ? OFFSET ?""", (lid, through, through, limit, offset)
    )
    return [dict(r, detail=json.loads(r["detail"])) for r in rows]


def messages(db: Connection, lid: int, limit: int = -1, offset: int = 0,
             through: int = -1) -> list[Record]:
    return [dict(row) for row in db.execute(
        """SELECT id,kind,body,state,attempts,channel,created,delivered_at,
                  idempotency_key, max(0,attempts-1) AS retries
           FROM outbox WHERE lead=? AND (?=-1 OR id<=?)
           ORDER BY id LIMIT ? OFFSET ?""", (lid, through, through, limit, offset)
    )]


def snapshot(db: Connection, lid: int) -> Record:
    return dict(lead_row(db, lid), history=history(db, lid), messages=messages(db, lid))


def move(db: Connection, lid: int, to: str) -> None:
    row = db.execute("SELECT status,decision FROM leads WHERE id=?", (lid,)).fetchone()
    if row is None:
        raise KeyError("Lead not found")
    old = row["status"]
    if to not in TRANSITIONS[old]:
        raise Conflict(f"Cannot change {old} to {to}")
    at = now()
    db.execute("UPDATE leads SET status=?,updated=? WHERE id=?", (to, at, lid))
    audit(db, lid, "status", before=old, after=to)
    if to == "Review":
        flag = json.loads(row["decision"]).get("flag") or "manual"
        db.execute(
            "INSERT INTO reviews(lead,reason,status,created) VALUES(?,?,'open',?)",
            (lid, flag, at),
        )
        audit(db, lid, "handover", reason=flag)
    elif to == "Opted out":
        db.execute(
            """UPDATE reviews SET status='cancelled',resolved_at=?
               WHERE lead=? AND status IN ('open','assigned')""", (at, lid)
        )
        audit(db, lid, "opt_out")


def review(db: Connection, lid: int, outcome: str | None, reviewer: str,
           feedback: str | None) -> Record:
    if outcome is None:
        move(db, lid, "Assigned")
        db.execute("UPDATE leads SET owner=? WHERE id=?", (reviewer, lid))
        db.execute(
            "UPDATE reviews SET reviewer=?,status='assigned' WHERE lead=?",
            (reviewer, lid),
        )
        audit(db, lid, "review_assigned")
    else:
        if outcome not in ("Qualified", "Unqualified", "Unsafe"):
            raise Conflict("Unknown outcome")
        move(db, lid, "Closed")
        at = now()
        db.execute("UPDATE leads SET outcome=? WHERE id=?", (outcome, lid))
        db.execute(
            """UPDATE reviews SET decision=?,feedback=?,resolved_at=?,status='resolved'
               WHERE lead=?""", (outcome, feedback, at, lid)
        )
        db.execute(
            "UPDATE errors SET resolved=1,resolved_at=? WHERE lead=? AND resolved=0",
            (at, lid),
        )
        audit(db, lid, "feedback", outcome=outcome)
    return snapshot(db, lid)


def issue(db: Connection, lid: int | None, stage: str, error: str, attempts: int) -> None:
    # Accept exception classes only. Never persist exception messages.
    safe = error if error.isidentifier() and len(error) <= 64 else "ProcessingError"
    db.execute(
        "INSERT INTO errors(lead,stage,attempts,reason,at) VALUES(?,?,?,?,?)",
        (lid, stage, attempts, safe, now()),
    )
    if lid is not None:
        audit(db, lid, "exception", stage=stage, error=safe, attempts=attempts)


def matching_ids(db: Connection, aliases: dict[str, str]) -> set[int]:
    return {
        row[0] for kind, value in aliases.items()
        for row in db.execute(
            "SELECT lead FROM aliases WHERE kind=? AND value=?", (kind, value)
        )
    }


def claim(db: Connection, key: str, signature: str, token: str, at: float,
          ttl: float) -> bool:
    """Reserve an event across workers, reclaiming abandoned reservations."""
    row = db.execute("SELECT * FROM inference_claims WHERE event=?", (key,)).fetchone()
    if row and row["fingerprint"] != signature:
        raise Conflict("Event ID reused for a different payload")
    if row and row["expires"] > at:
        return False
    db.execute(
        """INSERT INTO inference_claims VALUES(?,?,?,?)
           ON CONFLICT(event) DO UPDATE SET token=excluded.token, expires=excluded.expires""",
        (key, signature, token, at + ttl),
    )
    return True


def release(db: Connection, key: str, token: str) -> bool:
    return db.execute(
        "DELETE FROM inference_claims WHERE event=? AND token=?", (key, token)
    ).rowcount == 1


def lookup(db: Connection, lead: Lead) -> tuple[Record | None, set[int]]:
    aliases = lead.identities()
    matches = matching_ids(db, aliases)
    if matches:
        lid = min(matches)
        prior = lead_row(db, lid)
        contact = prior["contact"]
        if len(matches) > 1 or any(
            contact.get(k) and contact[k] != v for k, v in aliases.items()
        ):
            return prior, matches
        return prior, set()
    return None, set()


def resolve(db: Connection, lead: Lead) -> tuple[int, Record | None, set[int]]:
    """Return the lead, its prior data, and all disputed IDs. Never merge a dispute."""
    aliases = lead.identities()
    prior, conflicts = lookup(db, lead)
    if prior:
        lid = prior["id"]
        if conflicts:
            return lid, prior, conflicts
        contact = prior["contact"]
        contact.update(aliases)
        if lead.name and not contact.get("name"):
            contact["name"] = lead.name
        db.execute(
            "UPDATE leads SET contact=?,updated=? WHERE id=?", (pack(contact), now(), lid)
        )
    else:
        prior = None
        at = now()
        cursor = db.execute(
            """INSERT INTO leads(source,contact,fields,score,reason,confidence,
               decision,status,owner,created,updated)
               VALUES(?,?,'{}','Cold','',0,'{}','New','Intake',?,?)""",
            (lead.source, pack(dict(aliases, name=lead.name)), at, at),
        )
        lid = cursor.lastrowid
        audit(db, lid, "created", source=lead.source)
    db.executemany(
        """INSERT INTO aliases(kind,value,lead) VALUES(?,?,?)
           ON CONFLICT(kind,value) DO NOTHING""",
        [(k, v, lid) for k, v in aliases.items()],
    )
    return lid, prior, set()


def record(db: Connection, lid: int, facts: Facts, decision: Record) -> None:
    previous = lead_row(db, lid)
    # Preserve confirmed details for the CRM without changing policy inputs.
    fields = previous["fields"]
    for name in decision.get("cleared_fields", []):
        if name in ("budget_inr", "timeline_days", "role", "need"):
            fields[name] = None
    for name, value in facts.model_dump().items():
        if value is None or (name == "intent" and value == "unclear" and fields.get(name)):
            continue
        fields[name] = value
    stored = Facts.model_validate({**facts.model_dump(), **fields})
    owner = {
        "invite": "Sales", "follow_up": "Automation", "park": "Nurture",
        "review": "Review desk", "opt_out": "Suppressed",
    }[decision["route"]]
    db.execute(
        """UPDATE leads SET fields=?,score=?,reason=?,confidence=?,decision=?,
           owner=?,updated=? WHERE id=?""",
        (stored.model_dump_json(), decision["tier"], decision["reason"],
         decision["confidence"], pack(decision), owner, now(), lid),
    )
    audit(db, lid, "decision", **decision)
    if (previous["score"], previous["points"]) != (decision["tier"], decision["points"]):
        audit(db, lid, "score", before=previous["score"], after=decision["tier"],
              previous_points=previous["points"], points=decision["points"])


def replay(
    db: Connection, key: str, fingerprint: str, legacy: tuple[str, ...] = ()
) -> Record | None:
    row = db.execute("SELECT * FROM events WHERE event=?", (key,)).fetchone()
    if row is None:
        return None
    if row["fingerprint"] != fingerprint and row["fingerprint"] not in legacy:
        raise Conflict("Event ID reused for a different payload")
    lid = row["lead"]
    if row["result"] is None:
        # Legacy events did not retain their original response.
        return finish(db, key, lid, "replay")
    result = mask_disclosed_values(json.loads(row["result"]))
    return dict(result["lead"], duplicate="replay", timestamp=row["at"],
                processing_status=row["status"], submission=result.get("submission"),
                history=history(db, lid, through=result["audit_id"]),
                messages=messages(db, lid, through=result["message_id"]))


def capture(db: Connection, lead: Lead, lid: int, key: str, fingerprint: str) -> None:
    db.execute(
        """INSERT INTO events(event,fingerprint,lead,at,source,status)
           VALUES(?,?,?,?,?,'processing')""",
        (key, fingerprint, lid, lead.received_at.isoformat(), lead.source),
    )


def finish(
    db: Connection, key: str, lid: int, duplicate: str, submission: Record | None = None
) -> Record:
    # Keep immutable lead state and row boundaries instead of copying full histories.
    result = lead_row(db, lid)
    bounds = db.execute(
        """SELECT coalesce((SELECT max(id) FROM audit WHERE lead=?),0) AS audit_id,
                  coalesce((SELECT max(id) FROM outbox WHERE lead=?),0) AS message_id""",
        (lid, lid),
    ).fetchone()
    state = "conflict" if duplicate == "conflict" else "processed"
    receipt = db.execute(
        "UPDATE events SET status=?, result=? WHERE event=? RETURNING at,status",
        (state, pack(dict(bounds, lead=result, submission=submission)), key),
    ).fetchone()
    return dict(result, duplicate=duplicate, timestamp=receipt["at"],
                processing_status=receipt["status"], submission=submission,
                history=history(db, lid),
                messages=messages(db, lid))


def queue_message(db: Connection, lid: int, kind: str, body: str) -> int:
    cursor = db.execute(
        """INSERT INTO outbox(lead,kind,body,state,created,channel)
           VALUES(?,?,?,'pending',?,(SELECT source FROM events
           WHERE lead=? ORDER BY rowid DESC LIMIT 1))""", (lid, kind, body, now(), lid)
    )
    return cursor.lastrowid


def delivery(db: Connection, message_id: int, attempt: int, success: bool) -> None:
    db.execute(
        "UPDATE outbox SET state=?,attempts=?,delivered_at=? WHERE id=?",
        ("logged" if success else "failed", attempt, now() if success else None, message_id),
    )
