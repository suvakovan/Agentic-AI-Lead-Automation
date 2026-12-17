"""Project committed CRM outcomes into the existing conversation and review UI."""
import re
from sqlite3 import Connection

from app.conversations.conversation_manager import get_or_create_conversation, update_conversation_state
from app.database import repository as repo
from app.guardrails.privacy import mask_text
from app.schema import Lead
from app.services.handover_service import HandoverService

def sync_intake(db: Connection, lead: Lead, lead_id: int, event_key: str, workflow_id: str) -> None:
    """Share the CRM transaction; mirror receipts without sending any message."""
    row = repo.lead_row(db, lead_id)
    conversation = get_or_create_conversation(db, lead_id=lead_id, channel=lead.source)
    db.execute(
        """INSERT OR IGNORE INTO messages
        (conversation_id,lead_id,direction,channel,content,delivery_status,idempotency_key,created_at)
        VALUES(?,?,?,?,?,?,?,?)""",
        (conversation["id"], lead_id, "inbound", lead.source, mask_text(lead.text),
         "received", f"capture:{event_key}", repo.now()),
    )
    for receipt in db.execute("SELECT * FROM outbox WHERE lead=?", (lead_id,)).fetchall():
        db.execute(
            """INSERT OR IGNORE INTO messages
            (conversation_id,lead_id,direction,channel,template_id,template_version,content,
             delivery_status,idempotency_key,attempt_count,created_at)
            VALUES(?,?,?,?,?,?,?,?,?,?,?)""",
            (conversation["id"], lead_id, "outbound", receipt["channel"] or lead.source,
             receipt["kind"], "legacy-v1", receipt["body"], receipt["state"],
             f"outbox:{receipt['id']}", receipt["attempts"], receipt["created"]),
        )
    states = {
        "Invited": ("AWAITING_SLOT", "PREFERRED_TIME"),
        "Followed up": ("AWAITING_QUALIFICATION", "QUALIFICATION"),
        "Review": ("HUMAN_REVIEW", None), "Assigned": ("HUMAN_REVIEW", None),
        "Parked": ("PARKED", None), "Opted out": ("OPTED_OUT", None),
        "Closed": ("CLOSED", None),
    }
    if row["status"] in states:
        state, pending = states[row["status"]]
        update_conversation_state(db, conversation["id"], state=state,
                                  pending_response_type=pending, customer_turn=True)
    if row["status"] == "Review":
        flag = row["decision"].get("flag") or "routine_check"
        reason = {"injection":"prompt_injection", "low":"low_confidence",
                  "conflict":"identity_conflict", "failure":"provider_failure",
                  "sensitive":"human_requested"}.get(flag, flag)
        if flag == "sensitive" and re.search(r"\b(lawyer|sue|court|legal)\b", lead.text, re.I):
            reason = "legal_threat"
        HandoverService().create_or_reuse_ticket(
            db, lead_id=lead_id, reason_code=reason, reason_description=row["reason"],
            conversation_id=conversation["id"], workflow_thread_id=workflow_id,
            auto_assign=False,
        )

