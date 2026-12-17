"""Simulated webhook contracts. No connection to Meta or external senders."""

import sqlite3

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
from pydantic import ValidationError

from app.engine import Conflict, Engine, Offline
from app.schema import Instagram, Website, WhatsApp
from app.schemas.crm import WebhookError, WebhookResult

ERRORS = {
    code: {"model": WebhookError, "description": description}
    for code, description in {
        409: "Event ID reused with different data",
        422: "Invalid request body or field",
        500: "Processing interrupted. Retry the identical event",
        503: "Storage unavailable. Retry the same event ID",
    }.items()
}
ACTIONS = {
    "Followed up": "await_customer",
    "Invited": "await_meeting_preference",
    "Time requested": "await_confirmation",
    "Review": "human_review",
    "Assigned": "review_in_progress",
    "Opted out": "suppress",
    "Parked": "none",
    "Closed": "none",
}
MESSAGES = {
    "new": "Lead captured successfully.",
    "matched": "Enquiry linked to an existing lead.",
    "conflict": "Conflicting identifiers recorded without merging profiles.",
    "replay": "Previously recorded result returned. No new action taken.",
}


def capture(
    engine: Engine, item: Instagram | Website | WhatsApp, request: Request
) -> WebhookResult | JSONResponse:
    trace = str(request.state.correlation_id)
    try:
        result = engine.ingest(item, correlation_id=trace)
    except (Conflict, Offline, sqlite3.Error):
        raise
    except ValidationError:
        return JSONResponse(
            WebhookError(detail="Invalid normalized enquiry.", correlation_id=trace).model_dump(),
            422,
        )
    except Exception:
        return JSONResponse(
            WebhookError(detail="Unable to process enquiry.", correlation_id=trace).model_dump(),
            500,
        )

    if isinstance(item, Instagram):
        source = "instagram"
        event_id = item.mid
    elif isinstance(item, WhatsApp):
        source = "whatsapp"
        event_id = item.mid
    else:
        source = "website"
        event_id = item.submission_id
    marker = result["duplicate"]
    return WebhookResult.model_validate({
        **result,
        "success": result["processing_status"] in ("processed", "conflict"),
        "lead_id": result["id"],
        "lead_source": result["source"],
        "source": source,
        "event_id": event_id,
        "is_duplicate": marker == "replay",
        "correlation_id": trace,
        "next_action": ACTIONS.get(result["status"], "none"),
        "message": MESSAGES[marker],
    })


def webhook_router(service: Engine) -> APIRouter:
    router = APIRouter(prefix="/webhooks", tags=["Simulated webhooks"], responses=ERRORS)

    @router.post("/instagram", response_model=WebhookResult)
    def instagram(item: Instagram, request: Request) -> WebhookResult | JSONResponse:
        """Capture a simulated direct message, comment or lead form.

        Use a stable mid. The default is direct_message. A replay returns the
        original receipt with is_duplicate=true and a fresh X-Correlation-ID.
        """
        return capture(service, item, request)

    @router.post("/website", response_model=WebhookResult)
    def website(item: Website, request: Request) -> WebhookResult | JSONResponse:
        """Capture a contact form, consultation request or service enquiry.

        Use a stable submission_id. Customer answers are stored in submission.provided.
        The CRM status and suggested next action describe the recorded workflow state.
        """
        return capture(service, item, request)

    @router.post("/whatsapp", response_model=WebhookResult)
    def whatsapp(item: WhatsApp, request: Request) -> WebhookResult | JSONResponse:
        """Capture a simulated WhatsApp text message.

        Use a stable mid and an Indian mobile number. A replay returns the
        original receipt with is_duplicate=true and a fresh X-Correlation-ID.
        """
        return capture(service, item, request)

    return router
