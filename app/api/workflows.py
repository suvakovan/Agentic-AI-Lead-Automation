"""Staff-only workflow projections and decisions."""
import secrets
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Response
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, ConfigDict

from app.config import Settings
from app.engine import Engine
from app.workflows.state import ReviewDecision, ReviewInput


class WorkflowStatus(BaseModel):
    model_config = ConfigDict(extra="ignore")
    workflow_id: UUID
    workflow_status: Literal["reserved", "running", "pending_review", "completed", "failed"]
    correlation_id: UUID
    event_id: str
    lead_id: int | None
    current_node: str | None
    crm_status: str | None
    selected_action: str | None
    execution_mode: str | None
    action_status: str | None
    review_reason: str | None
    review_decision: ReviewDecision | None
    awaiting_decision: bool
    completed_nodes: list[str]
    started_at: str
    updated_at: str | None
    error_category: str | None
    inference_attempts: int
    retry_count: int
    processing_latency_ms: float | None
    score: dict | None
    qualification: dict | None
    missing_fields: list[str]
    budget_currency: str | None
    risk_flags: list[str]
    extraction_confidence: float | None
    provider: str | None
    model_name: str | None
    prompt_version: str | None
    tokens_in: int | None
    tokens_out: int | None
    estimated_cost_usd: float | None
    clarification_questions: list[str]


class Trace(BaseModel):
    model_config = ConfigDict(extra="ignore")
    workflow_id: UUID
    event_id: str
    node: str
    started_at: str
    ended_at: str
    duration_ms: float
    result: str
    correlation_id: UUID | None = None
    lead_id: int | None = None
    selected_action: str | None = None
    retry_count: int = 0
    provider: str | None = None
    prompt_version: str | None = None
    tokens_in: int | None = None
    tokens_out: int | None = None
    error_category: str | None = None
    failures: int = 0
    first_error: str | None = None
    resolved: bool = False
    paused_at: str | None = None


def reviewer_access(settings: Settings, *, replay_fixture: bool = False):
    bearer = HTTPBearer(auto_error=False, scheme_name="WorkflowReviewer")

    def authorize(authorization: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)]) -> None:
        expected = settings.workflow_reviewer_token.get_secret_value()
        if not expected.strip():
            if replay_fixture:
                return
            raise HTTPException(503, "Reviewer access is not configured.")
        supplied = authorization.credentials if authorization else ""
        if not secrets.compare_digest(supplied.encode(), expected.encode()):
            raise HTTPException(401, "Reviewer authorization required.")

    return authorize


def workflow_router(engine: Engine, settings: Settings) -> APIRouter:
    router = APIRouter(
        prefix="/api/v1/workflows", tags=["Staff workflows"],
        dependencies=[Depends(reviewer_access(settings))],
    )

    @router.get("/health")
    def health(response: Response) -> dict:
        ready = engine.workflows.store.healthy()
        response.status_code = 200 if ready else 503
        return {"status": "ok" if ready else "unavailable", "engine": "langgraph"}

    @router.get("/{workflow_id}", response_model=WorkflowStatus)
    def status(workflow_id: UUID) -> dict:
        return engine.workflows.status(str(workflow_id))

    @router.get("/{workflow_id}/history", response_model=list[Trace])
    def history(workflow_id: UUID) -> list[dict]:
        engine.workflows.store.lookup(str(workflow_id))
        return engine.workflows.store.history(str(workflow_id))

    @router.post("/{workflow_id}/resume", response_model=WorkflowStatus)
    def resume(workflow_id: UUID, body: ReviewInput) -> dict:
        return engine.workflows.resume(str(workflow_id), body)

    return router
