"""Centralized deterministic Phase 8 action router."""
from datetime import datetime
import hashlib
import json
from sqlite3 import Connection

from app.actions.followup_action import cancel_followups_for_lead, schedule_followup_reminder
from app.actions.handover_action import escalate_to_human
from app.actions.meeting_action import handle_slot_request, send_meeting_invitation
from app.actions.nurture_action import park_cold_lead
from app.config import Settings
from app.conversations.conversation_manager import get_or_create_conversation, update_conversation_state
from app.conversations.reply_handler import classify_reply
from app.database import repository as repo
from app.guardrails.consent_manager import revoke_consent
from app.guardrails.privacy import mask_text
from app.messaging.base import pick_recipient
from app.messaging.delivery_service import DeliveryService
from app.messaging.email_provider import SmtpEmailProvider
from app.messaging.simulation_provider import SimulationDeliveryProvider
from app.messaging.whatsapp_provider import WhatsAppCloudProvider
from app.policy import SERVICES
from app.scheduling.availability import AvailabilityConfig
from app.scheduling.booking_service import BookingService
from app.scheduling.google_calendar import GoogleCalendarProvider
from app.scheduling.mock_calendar import MockCalendarProvider
from app.services.handover_service import HandoverService


class ActionRouter:
    def __init__(self, engine, settings: Settings | None = None) -> None:
        self.engine = engine
        self.settings = settings or engine.extractor.settings
        s = self.settings
        smtp = SmtpEmailProvider(s)
        wa = getattr(engine, "whatsapp_provider", None) or WhatsAppCloudProvider(s)
        self.smtp_provider = smtp
        self.whatsapp_provider = wa
        self.simulation_provider = SimulationDeliveryProvider(engine.send_hook)
        smtp_active = smtp.configured and s.delivery_mode in ("smtp", "live")
        default_provider = smtp if smtp_active else self.simulation_provider
        channel_providers = {"whatsapp": wa} if wa.configured else {}
        self.delivery_provider = wa if (wa.configured and s.delivery_mode == "whatsapp") else default_provider
        self.delivery = DeliveryService(default_provider, channel_providers=channel_providers)

        gcal = GoogleCalendarProvider(s)
        self.calendar_provider = gcal if gcal.is_configured() else MockCalendarProvider(engine.open)
        self.booking = BookingService(self.calendar_provider, AvailabilityConfig.from_settings(s))

    def process_reply(
        self,
        db: Connection,
        *,
        lead_id: int,
        channel: str,
        text: str,
        event_id: str,
        now_utc: datetime | None = None,
    ) -> dict:
        fingerprint = hashlib.sha256(repo.pack({"channel": channel, "text": text}).encode()).hexdigest()
        prior = db.execute(
            "SELECT detail FROM audit WHERE lead=? AND step='conversation_reply' "
            "AND json_extract(detail,'$.event_id')=? ORDER BY id DESC LIMIT 1",
            (lead_id, event_id),
        ).fetchone()
        if prior:
            saved = json.loads(prior["detail"])
            if saved["fingerprint"] != fingerprint:
                raise repo.Conflict("Conversation event ID reused with different data")
            return {**saved["result"], "duplicate": True}
        conv = get_or_create_conversation(db, lead_id=lead_id, channel=channel)
        result = self._process_reply(db, lead_id=lead_id, channel=channel, text=text,
                                     event_id=event_id, now_utc=now_utc)
        db.execute(
            "INSERT INTO messages(conversation_id,lead_id,direction,channel,content,"
            "delivery_status,idempotency_key,created_at) VALUES(?,?,?,?,?,?,?,?)",
            (conv["id"], lead_id, "inbound", channel, mask_text(text), "received",
             f"reply:{lead_id}:{event_id}", repo.now()),
        )
        repo.audit(db, lead_id, "conversation_reply", event_id=event_id,
                   fingerprint=fingerprint, result=result)
        return result

    def _process_reply(
        self, db: Connection, *, lead_id: int, channel: str, text: str,
        event_id: str, now_utc: datetime | None = None,
    ) -> dict:
        lead = repo.lead_row(db, lead_id)
        conv = get_or_create_conversation(db, lead_id=lead_id, channel=channel)
        category = classify_reply(text, pending_response_type=conv.get("pending_response_type"))
        recipient = pick_recipient(lead["contact"], channel)

        if category == "OPT_OUT":
            cancel_followups_for_lead(db, lead_id, reason="Customer opted out")
            revoke_consent(db, lead_id, source=f"reply:{channel}")
            update_conversation_state(db, conv["id"], state="OPTED_OUT", customer_turn=True)
            return {"category": category, "action": "SUPPRESS_CONTACT", "status": "Opted out"}

        if lead["opted_out"]:
            return {"category": category, "action": "SUPPRESS_CONTACT", "status": "Opted out"}

        if category in ("HUMAN_ASSISTANCE", "COMPLAINT", "PROMPT_INJECTION"):
            from app.engine import hold

            reason = category.lower()
            escalate_to_human(db, lead_id=lead_id, channel=channel, reason=reason)
            hold(db, lead_id, "injection" if category == "PROMPT_INJECTION" else "sensitive")
            HandoverService().create_or_reuse_ticket(
                db, lead_id=lead_id, reason_code=reason,
                reason_description="Customer reply requires human attention.",
                conversation_id=conv["id"], auto_assign=False,
            )
            return {"category": category, "action": "CREATE_HUMAN_REVIEW",
                    "status": repo.lead_row(db, lead_id)["status"]}

        if lead["status"] in ("Review", "Assigned", "Closed"):
            return {"category": category, "action": "SUPPRESS_CONTACT", "status": lead["status"]}

        if category == "CANCEL_MEETING" and conv.get("active_booking_id"):
            cancelled = self.booking.cancel_meeting(db, conv["active_booking_id"], reason="Customer cancelled")
            if cancelled.get("status") == "CANCELLED" and recipient:
                self.delivery.send_templated(
                    db,
                    lead_id=lead_id,
                    conversation_id=conv["id"],
                    channel=channel,
                    recipient=recipient,
                    action="SEND_BOOKING_ACKNOWLEDGEMENT",
                    kind=f"cancel:{event_id}",
                    template_id="meeting_cancellation",
                    variables={"booking_ref": cancelled.get("calendar_event_ref") or f"MEET-{cancelled['id']}"},
                    idempotency_key=f"cancel:{event_id}",
                    bypass_outbox_kind_cap=True,
                )
            update_conversation_state(db, conv["id"], state="OPEN", pending_response_type=None, customer_turn=True)
            return {"category": category, "action": "CANCEL_MEETING", "meeting": cancelled}

        if category == "RESCHEDULE_MEETING" and conv.get("active_booking_id"):
            rescheduled = self.booking.reschedule_meeting(
                db, conv["active_booking_id"], preferred_time_text=text, now_utc=now_utc
            )
            if rescheduled.get("status") in ("CONFIRMED", "SIMULATED_CONFIRMED") and recipient:
                note = rescheduled.get("meeting_url") or "Simulation only — no external calendar event created."
                service = SERVICES.get(lead["fields"].get("need"), "project")
                self.delivery.send_templated(
                    db,
                    lead_id=lead_id,
                    conversation_id=conv["id"],
                    channel=channel,
                    recipient=recipient,
                    action="SEND_BOOKING_ACKNOWLEDGEMENT",
                    kind=f"reschedule:{event_id}",
                    template_id="meeting_reschedule",
                    variables={
                        "service": service,
                        "slot_display": rescheduled["start_at"],
                        "timezone": rescheduled["timezone"],
                        "booking_ref": rescheduled.get("calendar_event_ref") or f"MEET-{rescheduled['id']}",
                        "meeting_note": note,
                    },
                    idempotency_key=f"reschedule:{event_id}",
                    bypass_outbox_kind_cap=True,
                )
            elif rescheduled.get("conflict") and recipient:
                alts = rescheduled.get("alternatives", [])
                alt_text = "\n".join(f"- {a['display']} ({a['timezone']})" for a in alts) or "No slots available."
                self.delivery.send_templated(
                    db,
                    lead_id=lead_id,
                    conversation_id=conv["id"],
                    channel=channel,
                    recipient=recipient,
                    action="SEND_CLARIFICATION",
                    kind=f"reschedule-alt:{event_id}",
                    template_id="slot_alternatives",
                    variables={"timezone": alts[0]["timezone"] if alts else "Asia/Kolkata", "alternatives": alt_text},
                    idempotency_key=f"reschedule-alt:{event_id}",
                    bypass_outbox_kind_cap=True,
                )
            return {"category": category, "action": "RESCHEDULE_MEETING", "meeting": rescheduled}

        if category == "REJECT_MEETING":
            park_cold_lead(db, lead_id=lead_id, reason="Customer declined consultation")
            update_conversation_state(db, conv["id"], state="PARKED", pending_response_type=None, customer_turn=True)
            return {"category": category, "action": "PARK_LEAD", "status": "Parked"}

        if category == "PREFERRED_TIME":
            if conv["pending_response_type"] not in ("PREFERRED_TIME", "ALTERNATIVE_SLOT"):
                return {"category": category, "action": "CLARIFY"}
            cancel_followups_for_lead(db, lead_id, reason="Customer replied with slot")
            res = handle_slot_request(
                db,
                self.booking,
                self.delivery,
                lead_id=lead_id,
                conversation_id=conv["id"],
                channel=channel,
                recipient=recipient,
                need=lead["fields"].get("need"),
                preferred_time_text=text,
                booking_request_id=f"reply-{event_id}",
                now_utc=now_utc,
            )
            return {"category": category, "action": "BOOKING_FLOW", "booking": res}

        if category == "QUALIFICATION_UPDATE":
            cancel_followups_for_lead(db, lead_id, reason="Customer provided qualification update")
            update_conversation_state(db, conv["id"], state="OPEN", pending_response_type=None, customer_turn=True)
            return {"category": category, "action": "REQUALIFY_AT_SOURCE"}

        update_conversation_state(db, conv["id"], state=conv["state"], customer_turn=True)
        return {"category": category, "action": "CLARIFY"}

    def route_qualified_lead(
        self,
        db: Connection,
        *,
        lead_id: int,
        channel: str,
        decision: dict,
        event_id: str,
        now_utc: datetime | None = None,
    ) -> dict:
        lead = repo.lead_row(db, lead_id)
        conv = get_or_create_conversation(db, lead_id=lead_id, channel=channel)
        recipient = pick_recipient(lead["contact"], channel)
        route = decision["route"]
        if route == "opt_out":
            cancel_followups_for_lead(db, lead_id, reason="Opted out")
            update_conversation_state(db, conv["id"], state="OPTED_OUT")
            return {"action": "SUPPRESS_CONTACT"}
        if route == "review":
            escalate_to_human(db, lead_id=lead_id, channel=channel, reason=decision.get("flag") or "review")
            return {"action": "CREATE_HUMAN_REVIEW"}
        if route == "park":
            park_cold_lead(db, lead_id=lead_id, reason=decision.get("reason") or "Cold lead")
            update_conversation_state(db, conv["id"], state="PARKED")
            return {"action": "PARK_LEAD"}
        if route == "invite":
            cancel_followups_for_lead(db, lead_id, reason="Upgraded to Hot")
            return send_meeting_invitation(
                db,
                self.delivery,
                lead_id=lead_id,
                conversation_id=conv["id"],
                channel=channel,
                recipient=recipient,
                need=lead["fields"].get("need"),
                idempotency_key=f"invite:{lead_id}:{event_id}",
            )
        # Warm follow-up + optional reminder
        service = SERVICES.get(lead["fields"].get("need"), "project")
        questions = " ".join(decision.get("questions") or ["Could you share your budget and timeline?"])
        res = self.delivery.send_templated(
            db,
            lead_id=lead_id,
            conversation_id=conv["id"],
            channel=channel,
            recipient=recipient,
            action="SEND_FOLLOW_UP",
            kind="follow_up",
            template_id="warm_followup",
            variables={"service": service, "questions": questions},
            idempotency_key=f"followup:{lead_id}:{event_id}",
        )
        schedule_followup_reminder(
            db,
            lead_id=lead_id,
            delay_hours=self.settings.followup_reminder_hours,
            max_reminders=self.settings.max_followup_reminders,
            idempotency_key=f"reminder:{lead_id}:{event_id}",
            now_utc=now_utc,
        )
        update_conversation_state(
            db, conv["id"], state="AWAITING_QUALIFICATION", pending_response_type="QUALIFICATION", system_turn=True
        )
        return res
