"""Protected Phase 7 security, consent, and reliability administrative endpoints."""
import secrets
from typing import Annotated

from fastapi import APIRouter, Header, HTTPException, Path, Query

from app.config import Settings
from app.engine import Engine
from app.schemas.guardrail import ConsentState, ErrorResolutionRequest, GuardrailEvent
from app.services.guardrail_service import GuardrailService


def _require_staff(authorization: str | None, config: Settings) -> None:
    key = config.workflow_reviewer_token.get_secret_value()
    if not key:
        raise HTTPException(503, "Staff authorization is not configured.")
    if not secrets.compare_digest((authorization or "").encode(), ("Bearer " + key).encode()):
        raise HTTPException(401, "Staff authorization required.")


def guardrail_router(engine: Engine, config: Settings) -> APIRouter:
    router = APIRouter(prefix="/api/v1", tags=["Guardrails & Reliability"])
    service = GuardrailService(engine)

    @router.get("/guardrails/status")
    def guardrail_status(authorization: Annotated[str | None, Header()] = None) -> dict:
        _require_staff(authorization, config)
        return service.status()

    @router.get("/guardrails/statistics")
    def guardrail_statistics(authorization: Annotated[str | None, Header()] = None) -> dict:
        _require_staff(authorization, config)
        return service.statistics()

    @router.get("/guardrails/events", response_model=list[GuardrailEvent])
    def guardrail_events(
        authorization: Annotated[str | None, Header()] = None,
        limit: Annotated[int, Query(ge=1, le=200)] = 50,
        offset: Annotated[int, Query(ge=0)] = 0,
    ) -> list[dict]:
        _require_staff(authorization, config)
        return service.events(limit=limit, offset=offset)

    @router.get("/reliability/status")
    def reliability_status(authorization: Annotated[str | None, Header()] = None) -> dict:
        _require_staff(authorization, config)
        return service.reliability_status()

    @router.get("/errors")
    def errors(
        authorization: Annotated[str | None, Header()] = None,
        resolved: bool | None = None,
        stage: str | None = None,
        limit: Annotated[int, Query(ge=1, le=200)] = 50,
        offset: Annotated[int, Query(ge=0)] = 0,
    ) -> list[dict]:
        _require_staff(authorization, config)
        return service.errors(resolved=resolved, stage=stage, limit=limit, offset=offset)

    @router.post("/errors/{error_id}/retry")
    def retry_error(
        error_id: Annotated[int, Path(gt=0)],
        authorization: Annotated[str | None, Header()] = None,
    ) -> dict:
        _require_staff(authorization, config)
        return service.retry_error(error_id)

    @router.post("/errors/{error_id}/resolve")
    def resolve_error(
        error_id: Annotated[int, Path(gt=0)],
        body: ErrorResolutionRequest,
        authorization: Annotated[str | None, Header()] = None,
    ) -> dict:
        _require_staff(authorization, config)
        return service.resolve_error(error_id, body.resolution_note)

    @router.get("/leads/{lead_id}/consent", response_model=ConsentState)
    def get_consent(
        lead_id: Annotated[int, Path(gt=0)],
        authorization: Annotated[str | None, Header()] = None,
    ) -> dict:
        _require_staff(authorization, config)
        return service.get_consent(lead_id)

    @router.post("/leads/{lead_id}/opt-out", response_model=ConsentState)
    def opt_out(
        lead_id: Annotated[int, Path(gt=0)],
        authorization: Annotated[str | None, Header()] = None,
    ) -> dict:
        _require_staff(authorization, config)
        return service.opt_out(lead_id)

    return router
