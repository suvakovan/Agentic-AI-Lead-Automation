"""Hot lead consultation invitation and booking action handler."""
from datetime import datetime
from sqlite3 import Connection

from app.conversations.conversation_manager import update_conversation_state
from app.messaging.delivery_service import DeliveryService
from app.policy import SERVICES
from app.scheduling.booking_service import BookingService


def send_meeting_invitation(
    db: Connection,
    delivery: DeliveryService,
    *,
    lead_id: int,
    conversation_id: int,
    channel: str,
    recipient: str | None,
    need: str | None,
    idempotency_key: str,
) -> dict:
    service = SERVICES.get(need, "project")
    res = delivery.send_templated(
        db,
        lead_id=lead_id,
        conversation_id=conversation_id,
        channel=channel,
        recipient=recipient,
        action="SEND_MEETING_INVITATION",
        kind="invite",
        template_id="meeting_invitation",
        variables={"service": service},
        idempotency_key=idempotency_key,
        subject=f"Consultation Invitation: {service}",
    )
    if res.get("delivered"):
        update_conversation_state(
            db,
            conversation_id,
            state="AWAITING_SLOT",
            pending_response_type="PREFERRED_TIME",
            system_turn=True,
        )
    return res


def handle_slot_request(
    db: Connection,
    booking: BookingService,
    delivery: DeliveryService,
    *,
    lead_id: int,
    conversation_id: int,
    channel: str,
    recipient: str | None,
    need: str | None,
    preferred_time_text: str,
    booking_request_id: str,
    now_utc: datetime | None = None,
) -> dict:
    service = SERVICES.get(need, "project")
    outcome = booking.request_booking(
        db,
        lead_id=lead_id,
        booking_request_id=booking_request_id,
        preferred_time_text=preferred_time_text,
        now_utc=now_utc,
    )
    if outcome.get("clarification"):
        update_conversation_state(
            db,
            conversation_id,
            state="AWAITING_SLOT",
            pending_response_type="PREFERRED_TIME",
            customer_turn=True,
        )
        return {"status": "clarification_needed", "message": outcome["clarification"]}

    if outcome.get("conflict"):
        alts = outcome.get("alternatives", [])
        alt_text = "\n".join(f"- {a['display']} ({a['timezone']})" for a in alts) or "No slots available."
        delivery.send_templated(
            db,
            lead_id=lead_id,
            conversation_id=conversation_id,
            channel=channel,
            recipient=recipient,
            action="SEND_CLARIFICATION",
            kind=f"alternatives:{booking_request_id}",
            template_id="slot_alternatives",
            variables={"timezone": alts[0]["timezone"] if alts else "Asia/Kolkata", "alternatives": alt_text},
            idempotency_key=f"alt:{booking_request_id}",
            bypass_outbox_kind_cap=True,
        )
        update_conversation_state(
            db,
            conversation_id,
            state="AWAITING_ALTERNATIVE",
            pending_response_type="ALTERNATIVE_SLOT",
            customer_turn=True,
            system_turn=True,
        )
        return {"status": "conflict", "alternatives": alts, "reason": outcome.get("reason")}

    if outcome.get("status") in ("CONFIRMED", "SIMULATED_CONFIRMED"):
        note = outcome.get("meeting_url") or outcome.get("note") or "Simulation only — no external calendar event created."
        delivery.send_templated(
            db,
            lead_id=lead_id,
            conversation_id=conversation_id,
            channel=channel,
            recipient=recipient,
            action="SEND_BOOKING_ACKNOWLEDGEMENT",
            kind=f"confirm:{booking_request_id}",
            template_id="meeting_confirmation",
            variables={
                "service": service,
                "slot_display": outcome["start_at"],
                "timezone": outcome["timezone"],
                "booking_ref": outcome.get("calendar_event_ref") or f"MEET-{outcome['id']}",
                "meeting_note": note,
            },
            idempotency_key=f"confirm:{booking_request_id}",
            bypass_outbox_kind_cap=True,
        )
        update_conversation_state(
            db,
            conversation_id,
            state="BOOKED",
            pending_response_type=None,
            active_booking_id=outcome["id"],
            customer_turn=True,
            system_turn=True,
        )
    return outcome
