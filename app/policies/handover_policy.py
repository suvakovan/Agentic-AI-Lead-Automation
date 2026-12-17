"""Human handover priority engine, SLA targets, and grounded summary fallback."""
from datetime import datetime, timedelta, timezone

from app.schemas.handover import PriorityLevel, ReviewSummary

SLA_MINUTES: dict[PriorityLevel, int] = {
    "P0": 5,
    "P1": 15,
    "P2": 60,
    "P3": 240,
}

NEED_EXPERTISE = {
    "website": "Website Development",
    "app": "Mobile Application Development",
    "automation": "AI and Automation",
    "chatbot": "AI and Automation",
    "analytics": "AI and Automation",
    "cloud": "Cloud Solutions",
}


def classify_priority(reason_code: str) -> PriorityLevel:
    code = reason_code.lower()
    if any(k in code for k in ("legal", "privacy", "critical", "injection", "opt_out", "credential")):
        return "P0"
    if any(k in code for k in ("human", "complaint", "refund", "sensitive", "calendar", "delivery", "booking")):
        return "P1"
    if any(k in code for k in ("low", "conflict", "ambiguity", "failure", "enterprise", "pricing")):
        return "P2"
    return "P3"


def compute_due_at(priority: PriorityLevel, *, now_utc: datetime | None = None) -> str:
    ref = now_utc or datetime.now(timezone.utc)
    return (ref + timedelta(minutes=SLA_MINUTES[priority])).isoformat()


def is_overdue(due_at: str, status: str, *, now_utc: datetime | None = None) -> bool:
    if status in ("RESOLVED", "REJECTED", "CLOSED"):
        return False
    ref = now_utc or datetime.now(timezone.utc)
    return datetime.fromisoformat(due_at) < ref


def build_review_summary(lead: dict, reason_code: str) -> ReviewSummary:
    """Deterministic grounded handover summary fallback (never invents missing facts)."""
    fields = lead.get("fields", {})
    decision = lead.get("decision", {})
    contact = lead.get("contact", {})
    verified = []
    if fields.get("need"):
        verified.append(f"Customer requested {fields['need']} service")
    if fields.get("budget_inr") is not None:
        verified.append(f"Customer stated budget of INR {fields['budget_inr']}")
    if fields.get("timeline_days") is not None:
        verified.append(f"Customer stated timeline of {fields['timeline_days']} days")

    missing = list(decision.get("missing_fields") or [])
    return ReviewSummary(
        lead_name=contact.get("name"),
        company=fields.get("company"),
        service_required=fields.get("need"),
        budget_inr=fields.get("budget_inr"),
        timeline=f"Within {fields['timeline_days']} days" if fields.get("timeline_days") is not None else None,
        classification=lead.get("score", "Cold"),
        confidence=float(lead.get("confidence", 0.0)),
        handover_reason=reason_code,
        verified_facts=verified,
        missing_information=missing,
        recommended_next_action="Sales representative review",
        risk_flags=[reason_code.upper()],
    )
