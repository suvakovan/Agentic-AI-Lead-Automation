"""Phase 8 FastAPI endpoints for meetings, conversations, messaging, follow-ups, and integration status."""
import secrets
from typing import Annotated
from uuid import uuid4

from fastapi import APIRouter, Header, HTTPException, Path, Query

from app.actions.action_router import ActionRouter
from app.actions.followup_action import cancel_followups_for_lead
from app.config import Settings
from app.database import repository as repo
from app.database.connection import read_transaction
from app.engine import Engine
from app.guardrails.privacy import sanitize_audit_payload
from app.messaging.template_manager import render_template
from app.schemas.booking import MeetingCancel, MeetingRequest, MeetingReschedule
from app.schemas.conversation import ConversationReplyRequest
from app.schemas.message import CancelFollowupRequest, MessagePreviewRequest


def _require_staff(authorization: str | None, config: Settings) -> None:
    key = config.workflow_reviewer_token.get_secret_value()
    if not key:
        raise HTTPException(503, "Staff authorization is not configured.")
    if not secrets.compare_digest((authorization or "").encode(), ("Bearer " + key).encode()):
        raise HTTPException(401, "Staff authorization required.")


def actions_router(engine: Engine, config: Settings) -> APIRouter:
    router = APIRouter(prefix="/api/v1", tags=["Actions, Meetings & Messaging"])
    action_router = ActionRouter(engine, config)

    # --- MEETINGS (static paths before dynamic {meeting_id}) ---
    @router.get("/meetings/availability")
    def meetings_availability(
        authorization: Annotated[str | None, Header()] = None,
        timezone: str = "Asia/Kolkata",
        limit: Annotated[int, Query(ge=1, le=20)] = 3,
    ) -> list[dict]:
        _require_staff(authorization, config)
        return action_router.booking.availability(display_tz=timezone, limit=limit)

    @router.get("/meetings")
    def list_meetings(
        authorization: Annotated[str | None, Header()] = None,
        lead_id: int | None = None,
        limit: Annotated[int, Query(ge=1, le=200)] = 50,
        offset: Annotated[int, Query(ge=0)] = 0,
    ) -> list[dict]:
        _require_staff(authorization, config)
        with read_transaction(engine.path) as db:
            if lead_id is not None:
                rows = db.execute(
                    "SELECT * FROM meetings WHERE lead_id=? ORDER BY id DESC LIMIT ? OFFSET ?",
                    (lead_id, limit, offset),
                ).fetchall()
            else:
                rows = db.execute(
                    "SELECT * FROM meetings ORDER BY id DESC LIMIT ? OFFSET ?",
                    (limit, offset),
                ).fetchall()
            return [dict(r) for r in rows]

    @router.post("/meetings/request")
    def request_meeting(
        body: MeetingRequest,
        authorization: Annotated[str | None, Header()] = None,
    ) -> dict:
        _require_staff(authorization, config)
        def apply(db):
            return action_router.booking.request_booking(
                db,
                lead_id=body.lead_id,
                booking_request_id=body.booking_request_id,
                preferred_time_text=body.preferred_time_text,
                start_at=body.start_at,
                timezone_name=body.timezone,
                title=body.title,
            )
        return engine.transact(f"meet-req:{body.booking_request_id}", apply)

    @router.get("/meetings/{meeting_id}")
    def get_meeting(
        meeting_id: Annotated[int, Path(gt=0)],
        authorization: Annotated[str | None, Header()] = None,
    ) -> dict:
        _require_staff(authorization, config)
        with read_transaction(engine.path) as db:
            row = db.execute("SELECT * FROM meetings WHERE id=?", (meeting_id,)).fetchone()
            if row is None:
                raise KeyError("Meeting not found")
            return dict(row)

    @router.post("/meetings/{meeting_id}/confirm")
    def confirm_meeting(
        meeting_id: Annotated[int, Path(gt=0)],
        authorization: Annotated[str | None, Header()] = None,
    ) -> dict:
        _require_staff(authorization, config)
        def apply(db):
            return action_router.booking.confirm_meeting(db, meeting_id)
        try:
            return engine.transact(f"meet-conf:{meeting_id}", apply)
        except KeyError as exc:
            raise KeyError(str(exc)) from None

    @router.post("/meetings/{meeting_id}/reschedule")
    def reschedule_meeting(
        meeting_id: Annotated[int, Path(gt=0)],
        body: MeetingReschedule,
        authorization: Annotated[str | None, Header()] = None,
    ) -> dict:
        _require_staff(authorization, config)
        def apply(db):
            return action_router.booking.reschedule_meeting(
                db,
                meeting_id,
                preferred_time_text=body.preferred_time_text,
                start_at=body.start_at,
                timezone_name=body.timezone,
                reason=body.reason,
            )
        try:
            return engine.transact(f"meet-resched:{meeting_id}", apply)
        except KeyError as exc:
            raise KeyError(str(exc)) from None

    @router.post("/meetings/{meeting_id}/cancel")
    def cancel_meeting(
        meeting_id: Annotated[int, Path(gt=0)],
        body: MeetingCancel,
        authorization: Annotated[str | None, Header()] = None,
    ) -> dict:
        _require_staff(authorization, config)
        def apply(db):
            return action_router.booking.cancel_meeting(db, meeting_id, reason=body.reason)
        try:
            return engine.transact(f"meet-cancel:{meeting_id}", apply)
        except KeyError as exc:
            raise KeyError(str(exc)) from None

    # --- CONVERSATIONS ---
    @router.get("/leads/{lead_id}/conversations")
    def lead_conversations(
        lead_id: Annotated[int, Path(gt=0)],
        authorization: Annotated[str | None, Header()] = None,
    ) -> list[dict]:
        _require_staff(authorization, config)
        with read_transaction(engine.path) as db:
            repo.lead_row(db, lead_id)
            rows = db.execute(
                "SELECT * FROM conversations WHERE lead_id=? ORDER BY id DESC", (lead_id,)
            ).fetchall()
            return [dict(r) for r in rows]

    @router.get("/conversations/{conversation_id}/messages")
    def conversation_messages(
        conversation_id: Annotated[int, Path(gt=0)],
        authorization: Annotated[str | None, Header()] = None,
    ) -> list[dict]:
        _require_staff(authorization, config)
        with read_transaction(engine.path) as db:
            if not db.execute("SELECT 1 FROM conversations WHERE id=?", (conversation_id,)).fetchone():
                raise KeyError("Conversation not found")
            rows = db.execute(
                "SELECT * FROM messages WHERE conversation_id=? ORDER BY id ASC", (conversation_id,)
            ).fetchall()
            return [sanitize_audit_payload(dict(r)) for r in rows]

    @router.post("/conversations/{conversation_id}/reply")
    def conversation_reply(
        conversation_id: Annotated[int, Path(gt=0)],
        body: ConversationReplyRequest,
        authorization: Annotated[str | None, Header()] = None,
    ) -> dict:
        _require_staff(authorization, config)
        event_id = body.event_id or uuid4().hex[:16]
        def apply(db):
            conv = db.execute("SELECT * FROM conversations WHERE id=?", (conversation_id,)).fetchone()
            if conv is None:
                raise repo.NotFound("Conversation not found")
            return action_router.process_reply(
                db,
                lead_id=conv["lead_id"],
                channel=body.channel,
                text=body.text,
                event_id=event_id,
            )
        try:
            return engine.transact(f"conv-reply:{conversation_id}:{event_id}", apply)
        except repo.NotFound as exc:
            raise KeyError(str(exc)) from None

    # --- MESSAGING & FOLLOW-UPS ---
    @router.get("/messages")
    def list_messages(
        authorization: Annotated[str | None, Header()] = None,
        limit: Annotated[int, Query(ge=1, le=200)] = 50,
        offset: Annotated[int, Query(ge=0)] = 0,
    ) -> list[dict]:
        _require_staff(authorization, config)
        with read_transaction(engine.path) as db:
            rows = db.execute(
                "SELECT * FROM messages ORDER BY id DESC LIMIT ? OFFSET ?", (limit, offset)
            ).fetchall()
            return [sanitize_audit_payload(dict(r)) for r in rows]

    @router.get("/messages/{message_id}")
    def get_message(
        message_id: Annotated[int, Path(gt=0)],
        authorization: Annotated[str | None, Header()] = None,
    ) -> dict:
        _require_staff(authorization, config)
        with read_transaction(engine.path) as db:
            row = db.execute("SELECT * FROM messages WHERE id=?", (message_id,)).fetchone()
            if row is None:
                raise KeyError("Message not found")
            return sanitize_audit_payload(dict(row))

    @router.post("/messages/preview")
    def preview_message(
        body: MessagePreviewRequest,
        authorization: Annotated[str | None, Header()] = None,
    ) -> dict:
        _require_staff(authorization, config)
        try:
            rendered, spec = render_template(body.template_id, body.variables)
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from None
        return {
            "template_id": spec.template_id,
            "version": spec.version,
            "category": spec.category,
            "content": rendered,
        }

    @router.get("/followups")
    def list_followups(
        authorization: Annotated[str | None, Header()] = None,
        limit: Annotated[int, Query(ge=1, le=200)] = 50,
        offset: Annotated[int, Query(ge=0)] = 0,
    ) -> list[dict]:
        _require_staff(authorization, config)
        with read_transaction(engine.path) as db:
            rows = db.execute(
                "SELECT * FROM scheduled_actions ORDER BY id DESC LIMIT ? OFFSET ?",
                (limit, offset),
            ).fetchall()
            return [dict(r) for r in rows]

    @router.get("/followups/scheduled")
    def list_scheduled_followups(
        authorization: Annotated[str | None, Header()] = None,
    ) -> list[dict]:
        _require_staff(authorization, config)
        with read_transaction(engine.path) as db:
            rows = db.execute(
                "SELECT * FROM scheduled_actions WHERE status='PENDING' ORDER BY scheduled_at ASC"
            ).fetchall()
            return [dict(r) for r in rows]

    @router.post("/followups/{followup_id}/cancel")
    def cancel_followup(
        followup_id: Annotated[int, Path(gt=0)],
        body: CancelFollowupRequest,
        authorization: Annotated[str | None, Header()] = None,
    ) -> dict:
        _require_staff(authorization, config)
        def apply(db):
            row = db.execute("SELECT * FROM scheduled_actions WHERE id=?", (followup_id,)).fetchone()
            if row is None:
                raise repo.NotFound("Scheduled action not found")
            cancel_followups_for_lead(db, row["lead_id"], reason=body.reason)
            return dict(db.execute("SELECT * FROM scheduled_actions WHERE id=?", (followup_id,)).fetchone())
        try:
            return engine.transact(f"followup-cancel:{followup_id}", apply)
        except repo.NotFound as exc:
            raise KeyError(str(exc)) from None

    # --- PROVIDER STATUS ---
    @router.get("/integrations/calendar/status")
    def calendar_status(authorization: Annotated[str | None, Header()] = None) -> dict:
        _require_staff(authorization, config)
        return {
            "mode": action_router.calendar_provider.mode,
            "provider": action_router.calendar_provider.name,
            "configured": action_router.calendar_provider.is_configured(),
            "timezone": config.business_timezone,
            "working_hours": f"{config.business_start_hour:02d}:00-{config.business_end_hour:02d}:00",
        }

    @router.get("/integrations/messaging/status")
    def messaging_status(authorization: Annotated[str | None, Header()] = None) -> dict:
        _require_staff(authorization, config)
        return {
            "mode": action_router.delivery_provider.mode,
            "provider": action_router.delivery_provider.name,
            "email_enabled": config.email_enabled,
            "whatsapp_enabled": config.whatsapp_enabled,
            "whatsapp_configured": action_router.whatsapp_provider.configured,
            "allow_external_sends": config.allow_external_sends,
        }

    return router
