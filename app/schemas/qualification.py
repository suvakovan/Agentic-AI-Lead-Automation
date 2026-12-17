"""Public qualification contract. Facts remains the model and CRM contract."""

from typing import Literal

from pydantic import Field, field_validator

from app.schema import Facts
from app.schemas.intake import Budget, Message, Provided, Strict, validate_message


class Enquiry(Strict):
    text: Message
    provided: Provided = Field(default_factory=Provided)

    _message = field_validator("text")(validate_message)


class Qualification(Facts):
    project_description: str | None
    budget_currency: Literal["INR"] | None
    budget_min: Budget | None
    budget_max: Budget | None
    timeline_description: str | None
    decision_maker: bool | None
    decision_maker_role: str | None
    urgency: Literal["high", "medium", "low"] | None
    missing_fields: list[str]
    clarification_questions: list[str] = Field(max_length=2)
    risk_flags: list[str]
    ambiguities: list[str]
    extraction_confidence: float = Field(ge=0, le=1)
    supporting_evidence: dict[str, str]
    review_required: bool


class QualificationResponse(Strict):
    correlation_id: str
    qualification: Qualification
    inference: dict
