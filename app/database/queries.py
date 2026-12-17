"""Read projections. Only internal SQL fragments are composed, never user input."""

from sqlite3 import Connection
from typing import Any

from app.schemas.crm import ErrorQuery, LeadQuery, Page, ReviewQuery
from .connection import read_transaction
from .repository import Record, history, messages, snapshot

PageResult = tuple[list[Record], int]


def _page(db: Connection, columns: str, tables: str, filters: dict[str, Any],
          order: str, page: Page | None) -> PageResult:
    active = [(sql, v) for sql, v in filters.items() if v is not None]
    where = " AND ".join(sql for sql, _ in active) or "1"
    params = tuple(value for _, value in active)
    source = f"FROM {tables} WHERE {where}"
    bounds = page.bounds() if page else (-1, 0)
    rows = db.execute(
        f"SELECT {columns} {source} ORDER BY {order} LIMIT ? OFFSET ?",
        params + bounds,
    )
    items = [dict(r) for r in rows]
    total = db.execute(f"SELECT count(*) {source}", params).fetchone()[0]
    return items, total


class Queries:
    def __init__(self, path: str) -> None:
        self.path = path

    def get(self, lid: int) -> Record:
        with read_transaction(self.path) as db:
            return snapshot(db, lid)

    def leads(self, query: LeadQuery | None = None) -> PageResult:
        q = query or LeadQuery()
        filters = {
            "l.score=?": q.score or q.classification,
            "l.status=?": q.status,
            "r.status=?": q.review_status,
            """EXISTS (SELECT 1 FROM events e
                       WHERE e.lead=l.id AND e.source=?)""": q.source,
            """instr(lower(coalesce(json_extract(contact,'$.name'),'') || ' ' ||
                    coalesce(json_extract(contact,'$.email'),'') || ' ' ||
                    coalesce(json_extract(contact,'$.phone'),'') || ' ' ||
                    coalesce(json_extract(contact,'$.handle'),'') || ' ' ||
                    coalesce(json_extract(fields,'$.company'),'') || ' ' ||
                    coalesce(json_extract(fields,'$.need'),'')),lower(?))>0""": q.search,
        }
        columns = """l.id,l.source,l.status,l.score,l.points,l.owner,l.updated,
            l.outcome,l.opted_out,r.status AS review_status,
            json_extract(fields,'$.need') AS need,
            json_extract(l.decision,'$.flag') AS flag,
            (SELECT count(*) FROM outbox WHERE lead=l.id AND state='logged') AS sends"""
        with read_transaction(self.path) as db:
            return _page(db, columns, "leads l LEFT JOIN reviews r ON r.lead=l.id",
                         filters, "l.updated DESC,l.id DESC", query)

    def activity(self, lid: int, page: Page, *, outbox: bool = False) -> PageResult:
        table, fetch = ("outbox", messages) if outbox else ("audit", history)
        with read_transaction(self.path) as db:
            if not db.execute("SELECT 1 FROM leads WHERE id=?", (lid,)).fetchone():
                raise KeyError("Lead not found")
            total = db.execute(
                f"SELECT count(*) FROM {table} WHERE lead=?", (lid,)
            ).fetchone()[0]
            return fetch(db, lid, *page.bounds()), total

    def reviews(self, q: ReviewQuery) -> PageResult:
        with read_transaction(self.path) as db:
            return _page(
                db, "lead AS lead_id,reason,reviewer,status,decision,feedback,created,resolved_at",
                "reviews", {"status=?": q.status, "lead=?": q.lead_id},
                "created DESC,lead DESC", q,
            )

    def errors(self, q: ErrorQuery) -> PageResult:
        with read_transaction(self.path) as db:
            return _page(
                db, """id,lead AS lead_id,stage,reason,attempts,max(0,attempts-1)
                       AS retries,resolved,at,resolved_at""",
                "errors", {"resolved=?": q.resolved, "stage=?": q.stage, "lead=?": q.lead_id},
                "id DESC", q,
            )

    def analytics(self) -> Record:
        with read_transaction(self.path) as db:
            def counts(field: str) -> dict[str, int]:
                return dict(db.execute(
                    f"SELECT {field},count(*) FROM leads GROUP BY {field}"
                ).fetchall())

            totals = db.execute(
                """SELECT count(*) AS total_leads, coalesce(sum(opted_out),0) AS opted_out,
                   (SELECT count(*) FROM events) AS webhook_events,
                   (SELECT count(*) FROM outbox WHERE state='logged') AS messages_logged,
                   (SELECT count(*) FROM reviews WHERE status IN ('open','assigned'))
                   AS pending_reviews,
                   (SELECT count(*) FROM errors WHERE resolved=0) AS unresolved_errors
                   FROM leads"""
            ).fetchone()
            return dict(totals, by_score={"Hot": 0, "Warm": 0, "Cold": 0, **counts("score")},
                        by_source=counts("source"), by_status=counts("status"))
