"""Persisted channels contain references and bounded, customer-text-free projections."""
from dataclasses import dataclass
from typing import TYPE_CHECKING, Annotated, Literal, TypedDict
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.schema import Lead
from app.extract import Result

if TYPE_CHECKING:
    from app.engine import Engine


def visited(previous: list[str], new: list[str]) -> list[str]:
    return list(dict.fromkeys(previous + new))[-32:]


class Start(BaseModel):
    model_config = ConfigDict(extra="forbid")
    workflow_id: UUID
    thread_id: UUID
    correlation_id: UUID
    event_id: str = Field(pattern=r"^[0-9a-f]{64}$")
    source: Literal["website","instagram","whatsapp"]
    execution_mode: Literal["live","offline","replay"]
    started_at: str


ReviewDecision = Literal["approve_follow_up","request_information","reject","unsafe","close"]


class ReviewInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    decision: ReviewDecision


class LeadWorkflowState(TypedDict, total=False):
    workflow_id: str
    thread_id: str
    correlation_id: str
    event_id: str
    source: str
    execution_mode: str
    started_at: str
    updated_at: str
    current_node: str
    workflow_status: str
    lead_id: int | None
    crm_status: str | None
    previous_qualification: int | None
    sanitized_message: str
    duplicate: bool
    protected: bool
    conflict: bool
    risk: str
    risk_flags: list[str]
    budget_currency: str | None
    qualification_result: dict
    model_metadata: dict
    entity_refs: dict
    supporting_evidence: list[str]
    missing_fields: list[str]
    clarification_questions: list[str]
    extraction_confidence: float
    retry_count: int
    validation_errors: list[str]
    review_reason: str | None
    requires_human_review: bool
    review_decision: ReviewDecision
    selected_action: str
    action_status: str
    score: dict
    completed_nodes: Annotated[list[str], visited]
    processing_latency_ms: float


@dataclass
class Execution:
    engine: "Engine"
    run: dict
    lead: Lead | None = None
    legacy: tuple = ()
    result: Result | None = None
    receipt: dict | None = None
    prior: dict | None = None

