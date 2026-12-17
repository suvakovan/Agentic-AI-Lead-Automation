"""Phase 9 Human-in-the-Loop handover and review endpoints."""
from typing import Annotated

from fastapi import APIRouter, Header, Path, Query

from app.api.rbac import require_role
from app.config import Settings
from app.database import repository as repo
from app.database.connection import read_transaction
from app.engine import Engine
from app.schemas.handover import AssignRequest, ReviewDecisionRequest, VersionedActionRequest
from app.services.assignment_service import SalesAssignmentService
from app.services.handover_service import HandoverService
from app.services.review_service import ReviewService
from app.workflows.state import ReviewInput


def handovers_router(engine: Engine, config: Settings) -> APIRouter:
    router = APIRouter(prefix="/api/v1/handovers", tags=["Human Handovers"])
    assignment = SalesAssignmentService()
    handover = HandoverService(assignment)
    review = ReviewService()

    @router.get("")
    def list_handovers(
        authorization: Annotated[str | None, Header()] = None,
        x_reviewer_role: Annotated[str | None, Header()] = None,
        x_reviewer_id: Annotated[str | None, Header()] = None,
        status: str | None = None,
        priority: str | None = None,
        assigned_to: int | None = None,
        search: str | None = None,
        limit: Annotated[int, Query(ge=1, le=200)] = 50,
        offset: Annotated[int, Query(ge=0)] = 0,
    ) -> list[dict]:
        require_role(config, ("ADMIN", "SALES_MANAGER", "SALES_REP"), authorization, x_reviewer_role, x_reviewer_id)
        clauses, params = [], []
        if status:
            clauses.append("status=?")
            params.append(status)
        if priority:
            clauses.append("priority=?")
            params.append(priority)
        if assigned_to is not None:
            clauses.append("assigned_to=?")
            params.append(assigned_to)
        if search:
            clauses.append("(lower(reason_code) LIKE ? OR lower(reason_description) LIKE ?)")
            term = f"%{search.lower()}%"
            params.extend([term, term])
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        with read_transaction(engine.path) as db:
            rows = db.execute(
                f"SELECT * FROM human_handover_tickets {where} ORDER BY priority ASC, id DESC LIMIT ? OFFSET ?",
                (*params, limit, offset),
            ).fetchall()
            return [dict(r) for r in rows]

    @router.get("/{ticket_id}")
    def get_handover(
        ticket_id: Annotated[int, Path(gt=0)],
        authorization: Annotated[str | None, Header()] = None,
        x_reviewer_role: Annotated[str | None, Header()] = None,
        x_reviewer_id: Annotated[str | None, Header()] = None,
    ) -> dict:
        require_role(config, ("ADMIN", "SALES_MANAGER", "SALES_REP"), authorization, x_reviewer_role, x_reviewer_id)
        with read_transaction(engine.path) as db:
            try:
                return handover.get_ticket(db, ticket_id)
            except repo.NotFound as exc:
                raise KeyError(str(exc)) from None

    @router.post("/{ticket_id}/claim")
    def claim_handover(
        ticket_id: Annotated[int, Path(gt=0)],
        body: AssignRequest,
        authorization: Annotated[str | None, Header()] = None,
        x_reviewer_role: Annotated[str | None, Header()] = None,
        x_reviewer_id: Annotated[str | None, Header()] = None,
    ) -> dict:
        require_role(config, ("ADMIN", "SALES_MANAGER", "SALES_REP"), authorization, x_reviewer_role, x_reviewer_id)
        try:
            return engine.transact(
                f"claim:{ticket_id}:{body.expected_version}",
                lambda db: assignment.claim_ticket(
                    db, ticket_id=ticket_id, rep_id=body.representative_id, expected_version=body.expected_version
                ),
            )
        except repo.NotFound as exc:
            raise KeyError(str(exc)) from None

    @router.post("/{ticket_id}/assign")
    def assign_handover(
        ticket_id: Annotated[int, Path(gt=0)],
        body: AssignRequest,
        authorization: Annotated[str | None, Header()] = None,
        x_reviewer_role: Annotated[str | None, Header()] = None,
        x_reviewer_id: Annotated[str | None, Header()] = None,
    ) -> dict:
        _, reviewer_id = require_role(
            config, ("ADMIN", "SALES_MANAGER"), authorization, x_reviewer_role, x_reviewer_id
        )
        try:
            return engine.transact(
                f"assign:{ticket_id}:{body.expected_version}",
                lambda db: assignment.assign_ticket(
                    db,
                    ticket_id=ticket_id,
                    rep_id=body.representative_id,
                    assigned_by=reviewer_id,
                    reason=body.reason,
                    expected_version=body.expected_version,
                ),
            )
        except repo.NotFound as exc:
            raise KeyError(str(exc)) from None

    @router.post("/{ticket_id}/accept")
    def accept_handover(
        ticket_id: Annotated[int, Path(gt=0)],
        body: VersionedActionRequest,
        authorization: Annotated[str | None, Header()] = None,
        x_reviewer_role: Annotated[str | None, Header()] = None,
        x_reviewer_id: Annotated[str | None, Header()] = None,
    ) -> dict:
        _, reviewer_id = require_role(
            config, ("ADMIN", "SALES_MANAGER", "SALES_REP"), authorization, x_reviewer_role, x_reviewer_id
        )
        try:
            return engine.transact(
                f"accept:{ticket_id}:{body.expected_version}",
                lambda db: review.accept_ticket(
                    db, ticket_id=ticket_id, reviewer_id=reviewer_id, expected_version=body.expected_version
                ),
            )
        except repo.NotFound as exc:
            raise KeyError(str(exc)) from None

    @router.post("/{ticket_id}/review")
    def review_handover(
        ticket_id: Annotated[int, Path(gt=0)],
        body: ReviewDecisionRequest,
        authorization: Annotated[str | None, Header()] = None,
        x_reviewer_role: Annotated[str | None, Header()] = None,
        x_reviewer_id: Annotated[str | None, Header()] = None,
    ) -> dict:
        role, reviewer_id = require_role(
            config, ("ADMIN", "SALES_MANAGER", "SALES_REP"), authorization, x_reviewer_role, x_reviewer_id
        )
        if body.decision_type == "RECLASSIFY" and role not in ("ADMIN", "SALES_MANAGER"):
            from fastapi import HTTPException
            raise HTTPException(403, "Only ADMIN or SALES_MANAGER can reclassify leads.")
        try:
            return engine.transact(
                f"review:{ticket_id}:{body.idempotency_key}",
                lambda db: review.submit_decision(
                    db, ticket_id=ticket_id, reviewer_id=reviewer_id, req=body
                ),
            )
        except repo.NotFound as exc:
            raise KeyError(str(exc)) from None

    @router.post("/{ticket_id}/takeover")
    def takeover_handover(
        ticket_id: Annotated[int, Path(gt=0)],
        body: VersionedActionRequest,
        authorization: Annotated[str | None, Header()] = None,
        x_reviewer_role: Annotated[str | None, Header()] = None,
        x_reviewer_id: Annotated[str | None, Header()] = None,
    ) -> dict:
        _, reviewer_id = require_role(
            config, ("ADMIN", "SALES_MANAGER", "SALES_REP"), authorization, x_reviewer_role, x_reviewer_id
        )
        try:
            return engine.transact(
                f"takeover:{ticket_id}:{body.expected_version}",
                lambda db: review.takeover_ticket(
                    db,
                    ticket_id=ticket_id,
                    reviewer_id=reviewer_id,
                    expected_version=body.expected_version,
                    note=body.note,
                ),
            )
        except repo.NotFound as exc:
            raise KeyError(str(exc)) from None

    @router.post("/{ticket_id}/resume")
    def resume_handover(
        ticket_id: Annotated[int, Path(gt=0)],
        body: VersionedActionRequest,
        authorization: Annotated[str | None, Header()] = None,
        x_reviewer_role: Annotated[str | None, Header()] = None,
        x_reviewer_id: Annotated[str | None, Header()] = None,
    ) -> dict:
        _, reviewer_id = require_role(
            config, ("ADMIN", "SALES_MANAGER"), authorization, x_reviewer_role, x_reviewer_id
        )
        req = ReviewDecisionRequest(
            expected_version=body.expected_version,
            decision_type="RESUME_AUTOMATION",
            justification=body.note or "Resumed by authorized reviewer",
            idempotency_key=f"resume:{ticket_id}:{body.expected_version}",
        )
        try:
            res = engine.transact(
                f"resume:{ticket_id}:{body.expected_version}",
                lambda db: review.submit_decision(
                    db, ticket_id=ticket_id, reviewer_id=reviewer_id, req=req
                ),
            )
        except repo.NotFound as exc:
            raise KeyError(str(exc)) from None

        wf_id = res["ticket"].get("workflow_thread_id")
        if wf_id:
            try:
                wf_res = engine.workflows.resume(wf_id, ReviewInput(decision="approve_follow_up"))
                res["workflow"] = wf_res
            except Exception:
                res["workflow"] = None
        return res

    @router.post("/{ticket_id}/close")
    def close_handover(
        ticket_id: Annotated[int, Path(gt=0)],
        body: VersionedActionRequest,
        authorization: Annotated[str | None, Header()] = None,
        x_reviewer_role: Annotated[str | None, Header()] = None,
        x_reviewer_id: Annotated[str | None, Header()] = None,
    ) -> dict:
        _, reviewer_id = require_role(
            config, ("ADMIN", "SALES_MANAGER", "SALES_REP"), authorization, x_reviewer_role, x_reviewer_id
        )
        req = ReviewDecisionRequest(
            expected_version=body.expected_version,
            decision_type="CLOSE_LEAD",
            justification=body.note or "Closed by reviewer",
            idempotency_key=f"close:{ticket_id}:{body.expected_version}",
        )
        try:
            return engine.transact(
                f"close:{ticket_id}:{body.expected_version}",
                lambda db: review.submit_decision(
                    db, ticket_id=ticket_id, reviewer_id=reviewer_id, req=req
                ),
            )
        except repo.NotFound as exc:
            raise KeyError(str(exc)) from None

    return router
