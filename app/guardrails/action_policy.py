"""Centralized server-side action authorization policy."""
from sqlite3 import Connection

from app.guardrails.consent_manager import is_opted_out
from app.guardrails.input_validator import load_guardrail_policy
from app.reliability.rate_limiter import check_communication_limits
from app.schemas.guardrail import ActionAuthorization, LogicalAction

PROTECTED_STATUSES = frozenset({"Review", "Assigned", "Closed", "Opted out"})


def authorize_action(
    db: Connection,
    lead_id: int,
    action: LogicalAction,
    *,
    kind: str | None = None,
    reachable: bool = True,
    enforce_kind_uniqueness: bool = True,
) -> ActionAuthorization:
    """Enforce consent, CRM status, reachability, idempotency, and durable rate limits."""
    row = db.execute(
        "SELECT status, opted_out FROM leads WHERE id=?", (lead_id,)
    ).fetchone()
    if row is None:
        return ActionAuthorization(
            allowed=False, action=action, reason_code="LEAD_NOT_FOUND", requires_review=True
        )
    if is_opted_out(db, lead_id):
        return ActionAuthorization(
            allowed=False, action=action, reason_code="CUSTOMER_OPTED_OUT", requires_review=False
        )
    if row["status"] in PROTECTED_STATUSES:
        return ActionAuthorization(
            allowed=False, action=action, reason_code="PROTECTED_CRM_STATUS", requires_review=True
        )
    if action.startswith("SEND_"):
        if not reachable:
            return ActionAuthorization(
                allowed=False, action=action, reason_code="NO_CONTACT_CHANNEL", requires_review=True
            )
        limits = load_guardrail_policy()["communication_limits"]
        transactional = 0 if enforce_kind_uniqueness else limits["max_transactional_messages_per_lead"]
        allowed, reason_code = check_communication_limits(
            db,
            lead_id,
            kind=kind or action.lower(),
            max_total=limits["max_messages_per_lead"] + transactional,
            max_followups_24h=limits["max_marketing_followups_per_24h"],
            enforce_kind_uniqueness=enforce_kind_uniqueness,
            max_transactional=transactional or None,
        )
        if not allowed:
            return ActionAuthorization(
                allowed=False,
                action=action,
                reason_code=reason_code,
                requires_review=reason_code == "RATE_LIMIT_REACHED",
            )
    return ActionAuthorization(
        allowed=True, action=action, reason_code="AUTHORIZED", requires_review=False
    )
