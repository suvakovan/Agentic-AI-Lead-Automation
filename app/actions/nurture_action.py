"""Cold lead parking and optional consent-based nurture."""
from sqlite3 import Connection

from app.database import repository as repo
from app.guardrails.consent_manager import is_opted_out
from app.messaging.delivery_service import DeliveryService


def park_cold_lead(
    db: Connection,
    *,
    lead_id: int,
    reason: str,
) -> None:
    repo.move(db, lead_id, "Parked")
    repo.audit(db, lead_id, "action", action="park", reason=reason)


def send_optional_nurture(
    db: Connection,
    delivery: DeliveryService,
    *,
    lead_id: int,
    channel: str,
    recipient: str | None,
    idempotency_key: str,
) -> dict:
    if is_opted_out(db, lead_id):
        return {"delivered": False, "blocked": True, "reason_code": "CUSTOMER_OPTED_OUT"}
    lead = repo.lead_row(db, lead_id)
    if lead["status"] in ("Review", "Assigned", "Opted out"):
        return {"delivered": False, "blocked": True, "reason_code": "PROTECTED_CRM_STATUS"}
    return delivery.send_templated(
        db,
        lead_id=lead_id,
        conversation_id=None,
        channel=channel,
        recipient=recipient,
        action="SEND_FOLLOW_UP",
        kind="nurture",
        template_id="nurture",
        variables={},
        idempotency_key=idempotency_key,
    )
