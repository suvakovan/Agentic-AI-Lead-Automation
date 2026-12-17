"""Atomic scoring snapshots in the same transaction as CRM effects."""
import json
from sqlite3 import Connection

from app.database import repository as repo


def save(db: Connection, lead: int, event: str, workflow: str | None,
         previous: dict | None) -> None:
    current = repo.lead_row(db, lead)
    decision = current["decision"]
    if "rubric_version" not in decision:
        return
    db.execute(
        """INSERT INTO scoring_history(lead,event,workflow,at,previous_points,previous_tier,result)
           VALUES(?,?,?,?,?,?,?) ON CONFLICT(lead,event) DO NOTHING""",
        (lead, event, workflow, repo.now(), (previous or {}).get("points", 0),
         (previous or {}).get("score", "Cold"), repo.pack(decision)),
    )


def rows(db: Connection, lead: int, limit: int = 50, offset: int = 0) -> list[dict]:
    repo.lead_row(db, lead)
    result = []
    for row in db.execute(
        "SELECT * FROM scoring_history WHERE lead=? ORDER BY id DESC LIMIT ? OFFSET ?",
        (lead, limit, offset),
    ):
        data = dict(row)
        data["result"] = json.loads(data["result"])
        data["difference"] = data["result"]["points"] - data["previous_points"]
        result.append(data)
    return result
