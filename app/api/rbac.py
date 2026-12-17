"""Lightweight RBAC verification layered over WORKFLOW_REVIEWER_TOKEN."""
import secrets

from fastapi import Header, HTTPException

from app.config import Settings
from app.schemas.representative import StaffRole

VALID_ROLES: frozenset[str] = frozenset({"ADMIN", "SALES_MANAGER", "SALES_REP"})


def require_role(
    config: Settings,
    allowed: tuple[StaffRole, ...],
    authorization: str | None = Header(default=None),
    x_reviewer_role: str | None = Header(default=None),
    x_reviewer_id: str | None = Header(default=None),
) -> tuple[StaffRole, str]:
    expected = config.workflow_reviewer_token.get_secret_value()
    if not expected:
        raise HTTPException(503, "Reviewer access is not configured.")
    supplied = authorization.removeprefix("Bearer ") if authorization else ""
    if not secrets.compare_digest(supplied.encode(), expected.encode()):
        raise HTTPException(401, "Staff authorization required.")
    role = (x_reviewer_role or "ADMIN").upper()
    if role not in VALID_ROLES:
        raise HTTPException(403, "Invalid staff role.")
    if role not in allowed:
        raise HTTPException(403, f"Role '{role}' is not permitted for this operation.")
    reviewer_id = (x_reviewer_id or f"staff:{role.lower()}")[:80]
    return role, reviewer_id  # type: ignore[return-value]
