"""Validated schemas for Phase 7 guardrails, risk, consent, actions, and reliability."""
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class StrictGuardrailModel(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


RiskLevel = Literal["LOW", "MEDIUM", "HIGH", "CRITICAL"]
LogicalAction = Literal[
    "SEND_CLARIFICATION",
    "SEND_FOLLOW_UP",
    "SEND_MEETING_INVITATION",
    "SEND_BOOKING_ACKNOWLEDGEMENT",
    "PARK_LEAD",
    "CREATE_HUMAN_REVIEW",
    "SUPPRESS_CONTACT",
]


class RiskAssessment(StrictGuardrailModel):
    risk_level: RiskLevel
    risk_flags: list[str]
    reason_codes: list[str]
    requires_human_review: bool
    automated_contact_allowed: bool
    model_processing_allowed: bool
    recommended_safe_action: LogicalAction
    policy_version: str


class ActionAuthorization(StrictGuardrailModel):
    allowed: bool
    action: LogicalAction
    reason_code: str
    requires_review: bool


class ConsentState(StrictGuardrailModel):
    lead_id: int
    opted_out: bool
    status: str
    updated_at: str
    source: str | None = None


class GuardrailEvent(StrictGuardrailModel):
    id: int
    lead_id: int
    step: str
    at: str
    detail: dict[str, Any]


class ErrorResolutionRequest(StrictGuardrailModel):
    resolution_note: str = Field(min_length=1, max_length=500)
