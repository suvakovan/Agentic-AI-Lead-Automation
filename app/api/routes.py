"""HTTP adapters for the existing state machine and synthetic fixtures."""

import json
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Path, Query, Request, Response

from app.config import ROOT, Settings
from app.api.workflows import reviewer_access
from app.api.webhooks import webhook_router
from app.database.health import database_available
from app.database.queries import PageResult
from app.engine import Engine
from app.policy import LABELS
from app.schemas.crm import (
    Activity, Analytics, ErrorItem, ErrorQuery, LeadDetail, LeadListItem, LeadQuery,
    Message, Page, ReviewItem, ReviewQuery,
)
from app.schemas.requests import Assignment, Feedback, TimeRequest
from evaluation.samples import sample


LeadId = Annotated[int, Path(gt=0, le=2**63 - 1)]


def page_items(response: Response, result: PageResult) -> list[dict[str, Any]]:
    items, total = result
    response.headers["X-Total-Count"] = str(total)
    return items


def build_router(service: Engine, settings: Settings, *, replay_fixture: bool = False) -> APIRouter:
    reviewer = Depends(reviewer_access(settings, replay_fixture=replay_fixture))
    router = APIRouter()
    router.include_router(webhook_router(service))

    @router.get("/health")
    def health(response: Response) -> dict[str, str]:
        if not database_available(service.path):
            response.status_code = 503
            return {"status": "unavailable", "database": "unavailable"}
        return {"status": "ok", "database": "ok"}

    @router.get("/api/demo")
    def demo() -> dict[str, Any]:
        keys = ("H1", "W1", "C1", "S1", "D1", "N1", "S6", "A3")
        return {
            "mode": service.extractor.mode,
            "prompt": service.extractor.version,
            "samples": {k: sample(k).model_dump(exclude_none=True) for k in keys},
            "flags": LABELS,
        }

    @router.get("/api/v1/settings/runtime")
    def runtime_settings() -> dict[str, Any]:
        s = service.extractor.settings
        return {
            "app_name": "Relay AI",
            "app_env": s.app_env,
            "mode": service.extractor.mode,
            "provider": s.llm_provider,
            "model": service.extractor.model,
            "prompt_version": service.extractor.version,
            "delivery_mode": s.delivery_mode,
            "calendar_mode": s.calendar_mode,
            "business_timezone": s.business_timezone,
            "business_hours": f"{s.business_start_hour:02d}:00-{s.business_end_hour:02d}:00",
            "meeting_duration_minutes": s.meeting_duration_minutes,
            "followup_reminder_hours": s.followup_reminder_hours,
            "max_followup_reminders": s.max_followup_reminders,
            "rubric": service.rubric.model_dump(),
        }

    @router.get("/leads", response_model=list[LeadListItem])
    def leads(
        request: Request, response: Response, query: Annotated[LeadQuery, Query()]
    ) -> list[dict]:
        # Existing clients request the complete list without a query string.
        return page_items(response, service.crm.leads(query if request.query_params else None))

    @router.get("/leads/{lead_id}", response_model=LeadDetail)
    def lead(lead_id: LeadId) -> dict:
        return service.get(lead_id)

    @router.get("/leads/{lead_id}/history", response_model=list[Activity])
    def history(
        lead_id: LeadId, response: Response, query: Annotated[Page, Query()]
    ) -> list[dict]:
        return page_items(response, service.crm.activity(lead_id, query))

    @router.get("/leads/{lead_id}/messages", response_model=list[Message])
    def messages(
        lead_id: LeadId, response: Response, query: Annotated[Page, Query()]
    ) -> list[dict]:
        return page_items(response, service.crm.activity(lead_id, query, outbox=True))

    @router.get("/reviews", response_model=list[ReviewItem])
    def reviews(response: Response, query: Annotated[ReviewQuery, Query()]) -> list[dict]:
        return page_items(response, service.crm.reviews(query))

    @router.get("/errors", response_model=list[ErrorItem])
    def errors(response: Response, query: Annotated[ErrorQuery, Query()]) -> list[dict]:
        return page_items(response, service.crm.errors(query))

    @router.get("/analytics/summary", response_model=Analytics)
    def analytics() -> dict:
        return service.crm.analytics()

    @router.post("/leads/{lead_id}/time", response_model=LeadDetail)
    def time_request(lead_id: LeadId, data: TimeRequest) -> dict:
        return service.schedule(lead_id, data.when)

    @router.post("/leads/{lead_id}/accept", response_model=LeadDetail, dependencies=[reviewer])
    def accept(lead_id: LeadId, data: Assignment | None = None) -> dict:
        return service.take(lead_id, reviewer=(data or Assignment()).reviewer)

    @router.post("/leads/{lead_id}/resolve", response_model=LeadDetail, dependencies=[reviewer])
    def resolve(lead_id: LeadId, data: Feedback) -> dict:
        return service.take(lead_id, data.outcome, feedback=data.feedback)

    @router.get("/api/evaluation")
    def evaluation() -> list[dict[str, Any]]:
        runs = json.loads((ROOT / "evaluation" / "results.json").read_text("utf8"))
        return [{k: v for k, v in run.items() if k != "rows"} for run in runs]

    return router
