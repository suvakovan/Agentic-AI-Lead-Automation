"""Dashboard-ready handover, representative, and feedback analytics."""
from collections import Counter
from datetime import datetime
from sqlite3 import Connection

from app.policies.handover_policy import is_overdue
from app.policies.review_transitions import ACTIVE_TICKET_STATUSES
from app.services.feedback_service import FeedbackService


def handover_analytics(db: Connection, *, now_utc: datetime | None = None) -> dict:
    tickets = [dict(r) for r in db.execute("SELECT * FROM human_handover_tickets").fetchall()]
    total = len(tickets)
    pending = sum(t["status"] == "PENDING" for t in tickets)
    assigned = sum(t["status"] in ("ASSIGNED", "ACCEPTED", "IN_REVIEW") for t in tickets)
    critical = sum(t["priority"] == "P0" for t in tickets)
    overdue = sum(is_overdue(t["due_at"], t["status"], now_utc=now_utc) for t in tickets)
    resolved = sum(t["status"] in ("RESOLVED", "REJECTED", "CLOSED") for t in tickets)
    takeovers = sum(t["status"] == "MANUAL_TAKEOVER" for t in tickets)

    first_resp_mins = []
    res_mins = []
    for t in tickets:
        created = datetime.fromisoformat(t["created_at"])
        if t["accepted_at"]:
            first_resp_mins.append((datetime.fromisoformat(t["accepted_at"]) - created).total_seconds() / 60.0)
        if t["resolved_at"]:
            res_mins.append((datetime.fromisoformat(t["resolved_at"]) - created).total_seconds() / 60.0)

    fb = FeedbackService().summary(db)
    return {
        "total_handovers": total,
        "pending_reviews": pending,
        "assigned_reviews": assigned,
        "critical_tickets": critical,
        "overdue_tickets": overdue,
        "resolved_tickets": resolved,
        "avg_first_response_minutes": round(sum(first_resp_mins) / len(first_resp_mins), 2) if first_resp_mins else None,
        "avg_resolution_minutes": round(sum(res_mins) / len(res_mins), 2) if res_mins else None,
        "human_takeover_rate": round(takeovers / total, 4) if total else None,
        "ai_human_agreement_rate": fb["ai_human_agreement_rate"],
        "reason_distribution": dict(Counter(t["reason_code"] for t in tickets)),
    }


def representative_analytics(db: Connection) -> list[dict]:
    reps = [dict(r) for r in db.execute("SELECT * FROM sales_representatives ORDER BY id ASC").fetchall()]
    placeholders = ",".join("?" for _ in ACTIVE_TICKET_STATUSES)
    out = []
    for rep in reps:
        active = db.execute(
            f"SELECT count(*) FROM human_handover_tickets WHERE assigned_to=? AND status IN ({placeholders})",
            (rep["id"], *ACTIVE_TICKET_STATUSES),
        ).fetchone()[0]
        resolved = db.execute(
            "SELECT count(*) FROM human_handover_tickets WHERE assigned_to=? AND status IN ('RESOLVED','REJECTED','CLOSED')",
            (rep["id"],),
        ).fetchone()[0]
        out.append({
            "representative_id": rep["id"],
            "full_name": rep["full_name"],
            "department": rep["department"],
            "expertise": rep["expertise"],
            "availability_status": rep["availability_status"],
            "active_tickets": active,
            "resolved_tickets": resolved,
            "maximum_active_leads": rep["maximum_active_leads"],
        })
    return out
