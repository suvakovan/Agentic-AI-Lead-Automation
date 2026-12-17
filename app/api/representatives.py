"""Phase 9 Sales Representative management endpoints."""
from typing import Annotated

from fastapi import APIRouter, Header, Path

from app.api.rbac import require_role
from app.config import Settings
from app.database import repository as repo
from app.database.connection import read_transaction
from app.engine import Engine
from app.schemas.representative import AvailabilityUpdate, RepresentativeCreate
from app.services.assignment_service import SalesAssignmentService


def representatives_router(engine: Engine, config: Settings) -> APIRouter:
    router = APIRouter(prefix="/api/v1/representatives", tags=["Sales Representatives"])
    service = SalesAssignmentService()

    @router.get("")
    def list_reps(
        authorization: Annotated[str | None, Header()] = None,
        x_reviewer_role: Annotated[str | None, Header()] = None,
        x_reviewer_id: Annotated[str | None, Header()] = None,
    ) -> list[dict]:
        require_role(config, ("ADMIN", "SALES_MANAGER", "SALES_REP"), authorization, x_reviewer_role, x_reviewer_id)
        with read_transaction(engine.path) as db:
            return service.list_reps(db)

    @router.post("")
    def create_rep(
        body: RepresentativeCreate,
        authorization: Annotated[str | None, Header()] = None,
        x_reviewer_role: Annotated[str | None, Header()] = None,
        x_reviewer_id: Annotated[str | None, Header()] = None,
    ) -> dict:
        require_role(config, ("ADMIN",), authorization, x_reviewer_role, x_reviewer_id)
        return engine.transact(f"rep-create:{body.email}", lambda db: service.create_rep(db, body))

    @router.get("/{rep_id}")
    def get_rep(
        rep_id: Annotated[int, Path(gt=0)],
        authorization: Annotated[str | None, Header()] = None,
        x_reviewer_role: Annotated[str | None, Header()] = None,
        x_reviewer_id: Annotated[str | None, Header()] = None,
    ) -> dict:
        require_role(config, ("ADMIN", "SALES_MANAGER", "SALES_REP"), authorization, x_reviewer_role, x_reviewer_id)
        with read_transaction(engine.path) as db:
            try:
                return service.get_rep(db, rep_id)
            except repo.NotFound as exc:
                raise KeyError(str(exc)) from None

    @router.patch("/{rep_id}/availability")
    def update_availability(
        rep_id: Annotated[int, Path(gt=0)],
        body: AvailabilityUpdate,
        authorization: Annotated[str | None, Header()] = None,
        x_reviewer_role: Annotated[str | None, Header()] = None,
        x_reviewer_id: Annotated[str | None, Header()] = None,
    ) -> dict:
        require_role(config, ("ADMIN", "SALES_MANAGER", "SALES_REP"), authorization, x_reviewer_role, x_reviewer_id)
        try:
            return engine.transact(
                f"rep-avail:{rep_id}", lambda db: service.update_availability(db, rep_id, body)
            )
        except repo.NotFound as exc:
            raise KeyError(str(exc)) from None

    @router.get("/{rep_id}/workload")
    def get_workload(
        rep_id: Annotated[int, Path(gt=0)],
        authorization: Annotated[str | None, Header()] = None,
        x_reviewer_role: Annotated[str | None, Header()] = None,
        x_reviewer_id: Annotated[str | None, Header()] = None,
    ) -> dict:
        require_role(config, ("ADMIN", "SALES_MANAGER", "SALES_REP"), authorization, x_reviewer_role, x_reviewer_id)
        with read_transaction(engine.path) as db:
            try:
                return service.rep_workload(db, rep_id)
            except repo.NotFound as exc:
                raise KeyError(str(exc)) from None

    return router
