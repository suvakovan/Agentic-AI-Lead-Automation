"""Phase 9 human feedback and outcome endpoints."""
from typing import Annotated

from fastapi import APIRouter, Header, Path

from app.api.rbac import require_role
from app.config import Settings
from app.database.connection import read_transaction
from app.engine import Engine
from app.schemas.feedback import FeedbackCreate
from app.services.feedback_service import FeedbackService


def feedback_router(engine: Engine, config: Settings) -> APIRouter:
    router = APIRouter(prefix="/api/v1", tags=["Human Feedback"])
    service = FeedbackService()

    @router.post("/leads/{lead_id}/feedback")
    def record_feedback(
        lead_id: Annotated[int, Path(gt=0)],
        body: FeedbackCreate,
        authorization: Annotated[str | None, Header()] = None,
        x_reviewer_role: Annotated[str | None, Header()] = None,
        x_reviewer_id: Annotated[str | None, Header()] = None,
    ) -> dict:
        _, reviewer_id = require_role(
            config, ("ADMIN", "SALES_MANAGER", "SALES_REP"), authorization, x_reviewer_role, x_reviewer_id
        )
        return engine.transact(
            f"fb:{lead_id}",
            lambda db: service.record_feedback(
                db,
                lead_id=lead_id,
                reviewer_id=reviewer_id,
                data=body,
                model_version=engine.extractor.model,
                prompt_version=engine.extractor.version,
            ),
        )

    @router.get("/leads/{lead_id}/feedback")
    def list_lead_feedback(
        lead_id: Annotated[int, Path(gt=0)],
        authorization: Annotated[str | None, Header()] = None,
        x_reviewer_role: Annotated[str | None, Header()] = None,
        x_reviewer_id: Annotated[str | None, Header()] = None,
    ) -> list[dict]:
        require_role(config, ("ADMIN", "SALES_MANAGER", "SALES_REP"), authorization, x_reviewer_role, x_reviewer_id)
        with read_transaction(engine.path) as db:
            return service.list_for_lead(db, lead_id)

    @router.get("/feedback/summary")
    def feedback_summary(
        authorization: Annotated[str | None, Header()] = None,
        x_reviewer_role: Annotated[str | None, Header()] = None,
        x_reviewer_id: Annotated[str | None, Header()] = None,
    ) -> dict:
        require_role(config, ("ADMIN", "SALES_MANAGER"), authorization, x_reviewer_role, x_reviewer_id)
        with read_transaction(engine.path) as db:
            return service.summary(db)

    return router
