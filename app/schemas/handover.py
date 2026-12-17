"""Phase 9 handover, review, and summary schemas."""
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class StrictHandoverModel(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


PriorityLevel = Literal["P0", "P1", "P2", "P3"]
TicketStatus = Literal[
    "PENDING",
    "ASSIGNED",
    "ACCEPTED",
    "IN_REVIEW",
    "AWAITING_INFORMATION",
    "MANUAL_TAKEOVER",
    "RESOLVED",
    "REJECTED",
    "CLOSED",
]
ReviewActionType = Literal[
    "APPROVE",
    "REJECT",
    "EDIT_AND_APPROVE",
    "RECLASSIFY",
    "REQUEST_INFORMATION",
    "MANUAL_TAKEOVER",
    "RESUME_AUTOMATION",
    "CLOSE_LEAD",
]


class ReviewSummary(StrictHandoverModel):
    lead_name: str | None = None
    company: str | None = None
    service_required: str | None = None
    budget_inr: int | None = None
    timeline: str | None = None
    classification: str
    confidence: float
    handover_reason: str
    verified_facts: list[str]
    missing_information: list[str]
    recommended_next_action: str
    risk_flags: list[str]


class AssignRequest(StrictHandoverModel):
    representative_id: int = Field(gt=0)
    reason: str = Field(default="Manual assignment", min_length=1, max_length=200)
    expected_version: int = Field(ge=1)


class VersionedActionRequest(StrictHandoverModel):
    expected_version: int = Field(ge=1)
    note: str = Field(default="", max_length=300)


class ReviewDecisionRequest(StrictHandoverModel):
    expected_version: int = Field(ge=1)
    decision_type: ReviewActionType
    justification: str = Field(min_length=1, max_length=500)
    corrected_fields: dict[str, Any] = Field(default_factory=dict)
    new_classification: Literal["Hot", "Warm", "Cold"] | None = None
    idempotency_key: str = Field(min_length=1, max_length=120)
