"""Deterministic 9-state human review ticket state machine."""
from app.database import repository as repo

ACTIVE_TICKET_STATUSES = frozenset({
    "PENDING",
    "ASSIGNED",
    "ACCEPTED",
    "IN_REVIEW",
    "AWAITING_INFORMATION",
    "MANUAL_TAKEOVER",
})

ALLOWED_REVIEW_TRANSITIONS: dict[str, set[str]] = {
    "PENDING": {"ASSIGNED", "MANUAL_TAKEOVER", "REJECTED", "CLOSED"},
    "ASSIGNED": {"ACCEPTED", "ASSIGNED", "MANUAL_TAKEOVER", "REJECTED", "CLOSED"},
    "ACCEPTED": {"IN_REVIEW", "MANUAL_TAKEOVER", "RESOLVED", "REJECTED"},
    "IN_REVIEW": {"AWAITING_INFORMATION", "MANUAL_TAKEOVER", "RESOLVED", "REJECTED", "ASSIGNED"},
    "AWAITING_INFORMATION": {"IN_REVIEW", "MANUAL_TAKEOVER", "RESOLVED", "REJECTED"},
    "MANUAL_TAKEOVER": {"IN_REVIEW", "RESOLVED", "CLOSED"},
    "RESOLVED": {"CLOSED", "IN_REVIEW"},
    "REJECTED": {"CLOSED", "IN_REVIEW"},
    "CLOSED": set(),
}


def validate_review_transition(current: str, target: str) -> str:
    if current == target:
        return target
    if target not in ALLOWED_REVIEW_TRANSITIONS.get(current, set()):
        raise repo.Conflict(f"Invalid review state transition: {current} -> {target}")
    return target
