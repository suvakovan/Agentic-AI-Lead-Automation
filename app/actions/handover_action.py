"""Human handover action and reminder cancellation."""
from sqlite3 import Connection

from app.actions.followup_action import cancel_followups_for_lead
from app.conversations.conversation_manager import get_or_create_conversation, update_conversation_state
from app.database import repository as repo


def escalate_to_human(
    db: Connection,
    *,
    lead_id: int,
    channel: str,
    reason: str,
) -> dict:
    cancel_followups_for_lead(db, lead_id, reason=f"Escalated: {reason}")
    conv = get_or_create_conversation(db, lead_id=lead_id, channel=channel, initial_state="HUMAN_REVIEW")
    update_conversation_state(db, conv["id"], state="HUMAN_REVIEW", pending_response_type=None)
    repo.audit(db, lead_id, "handover", reason=reason)
    return conv
