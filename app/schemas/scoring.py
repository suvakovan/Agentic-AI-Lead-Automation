"""Strict boundaries for synthetic previews and scoring projections."""
from typing import Literal
from pydantic import Field
from app.schema import Facts
from app.schemas.intake import Strict


class ScoreInput(Strict):
    facts: Facts
    currency: str | None = Field(default="INR", max_length=8)
    budget_confirmed: bool = True
    extraction_confidence: float | None = Field(default=None, ge=0, le=1)
    ambiguities: list[str] = Field(default_factory=list, max_length=20)
    reachable: bool = True
    block: Literal["conflict", "failure", "low", "no_contact", "limit", "delivery"] | None = None


class Signal(Strict):
    id: str
    name: str
    maximum: int = Field(ge=0, le=100)
    awarded: int = Field(ge=0, le=100)
    evidence: str | int | None
    result: Literal["awarded", "not_eligible", "missing"]
    explanation: str
    missing: bool


class ScoreResult(Strict):
    cleared_fields: list[str] = Field(default_factory=list)
    tier: Literal["Hot", "Warm", "Cold"]
    points: int = Field(ge=0, le=100)
    confidence: float = Field(ge=0, le=1)
    confidence_band: Literal["High", "Moderate", "Low"]
    signals: list[list]
    breakdown: list[Signal]
    reason: str
    route: Literal["invite", "follow_up", "park", "review", "opt_out"]
    flag: str | None
    questions: list[str]
    missing_fields: list[str]
    review_required: bool
    rubric_version: str
    configuration_hash: str
    scored_at: str
    budget_confirmed: bool
    currency: str | None
    extraction_confidence: float | None
    ambiguities: list[str]
