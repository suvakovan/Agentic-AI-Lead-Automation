"""Phase 9 dashboard-ready handover, representative, and feedback analytics endpoints."""
from typing import Annotated

from fastapi import APIRouter, Header

from app.api.rbac import require_role
from app.config import Settings
from app.database.connection import read_transaction
from app.engine import Engine
from app.services.feedback_service import FeedbackService
from app.services.handover_analytics import handover_analytics, representative_analytics


def analytics_router(engine: Engine, config: Settings) -> APIRouter:
    router = APIRouter(prefix="/api/v1/analytics", tags=["Phase 9 Analytics"])

    @router.get("/handovers")
    def handovers_stats(
        authorization: Annotated[str | None, Header()] = None,
        x_reviewer_role: Annotated[str | None, Header()] = None,
        x_reviewer_id: Annotated[str | None, Header()] = None,
    ) -> dict:
        require_role(config, ("ADMIN", "SALES_MANAGER"), authorization, x_reviewer_role, x_reviewer_id)
        with read_transaction(engine.path) as db:
            return handover_analytics(db)

    @router.get("/representatives")
    def representatives_stats(
        authorization: Annotated[str | None, Header()] = None,
        x_reviewer_role: Annotated[str | None, Header()] = None,
        x_reviewer_id: Annotated[str | None, Header()] = None,
    ) -> list[dict]:
        require_role(config, ("ADMIN", "SALES_MANAGER"), authorization, x_reviewer_role, x_reviewer_id)
        with read_transaction(engine.path) as db:
            return representative_analytics(db)

    @router.get("/human-feedback")
    def human_feedback_stats(
        authorization: Annotated[str | None, Header()] = None,
        x_reviewer_role: Annotated[str | None, Header()] = None,
        x_reviewer_id: Annotated[str | None, Header()] = None,
    ) -> dict:
        require_role(config, ("ADMIN", "SALES_MANAGER"), authorization, x_reviewer_role, x_reviewer_id)
        with read_transaction(engine.path) as db:
            return FeedbackService().summary(db)

    return router
