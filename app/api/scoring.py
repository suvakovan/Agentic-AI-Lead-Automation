"""Deterministic scoring APIs. Previews and rescores never send messages."""
import secrets
from typing import Annotated
from fastapi import APIRouter, Header, HTTPException, Path, Query
from pydantic import BaseModel
from app.config import Settings
from app.engine import Engine
from app.schemas.scoring import ScoreInput, ScoreResult
from app.services.scoring_service import ScoringService


class ScoreSnapshot(BaseModel):
    lead_id: int
    result: dict
    versioned: bool | None = None
    duplicate: bool | None = None


class HistoryItem(BaseModel):
    id: int
    lead: int
    event: str
    workflow: str | None
    at: str
    previous_points: int
    previous_tier: str
    result: ScoreResult
    difference: int


def scoring_router(engine: Engine, config: Settings) -> APIRouter:
    router = APIRouter(prefix="/api/v1", tags=["Scoring"])
    service = ScoringService(engine)

    @router.get("/scoring/rubric")
    def rubric() -> dict:
        return {**engine.rubric.model_dump(), "configuration_hash": engine.rubric.fingerprint}

    @router.post("/scoring/preview", response_model=ScoreResult)
    def preview(data: ScoreInput) -> ScoreResult:
        from app.scoring.engine import evaluate
        return evaluate(data, engine.rubric)

    @router.get("/scoring/statistics")
    def statistics() -> dict:
        return service.statistics()

    @router.get("/leads/{lead_id}/score", response_model=ScoreSnapshot)
    def score(lead_id: Annotated[int, Path(gt=0)]) -> dict:
        return service.score(lead_id)

    @router.get("/leads/{lead_id}/score-history", response_model=list[HistoryItem])
    def history(lead_id: Annotated[int, Path(gt=0)],
                limit: Annotated[int, Query(ge=1, le=200)] = 50,
                offset: Annotated[int, Query(ge=0)] = 0) -> list:
        return service.history(lead_id, limit, offset)

    @router.post("/leads/{lead_id}/rescore", response_model=ScoreSnapshot)
    def rescore(lead_id: Annotated[int, Path(gt=0)],
                authorization: Annotated[str | None, Header()] = None) -> dict:
        key = config.workflow_reviewer_token.get_secret_value()
        if not key:
            raise HTTPException(503, "Reviewer access is not configured.")
        if not secrets.compare_digest((authorization or "").encode(), ("Bearer " + key).encode()):
            raise HTTPException(401, "Reviewer authorization required.")
        return service.rescore(lead_id)

    return router
