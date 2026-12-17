"""Validate a complete rubric before serving requests."""
import hashlib
import json
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.config import ROOT


class StrictConfig(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)


class Weights(StrictConfig):
    business_need: int = Field(ge=0)
    budget: int = Field(ge=0)
    timeline: int = Field(ge=0)
    purchase_intent: int = Field(ge=0)
    decision_authority: int = Field(ge=0)


class Thresholds(StrictConfig):
    hot: int = Field(ge=1, le=100)
    warm: int = Field(ge=1, le=100)
    human_review_confidence: float = Field(ge=0, le=1)


class Confidence(StrictConfig):
    base: float = Field(ge=0, le=1)
    available_field: float = Field(ge=0, le=1)
    cold: float = Field(ge=0, le=1)
    unclear: float = Field(ge=0, le=1)
    extraction_weight: float = Field(ge=0, le=1)
    ambiguity_penalty: float = Field(ge=0, le=1)


class Rubric(StrictConfig):
    version: str = Field(pattern=r"^\d+\.\d+\.\d+$")
    currency: str = Field(pattern="^INR$")
    minimum_budget: int = Field(gt=0, le=1_000_000_000)
    urgent_timeline_days: int = Field(ge=0, le=3650)
    weights: Weights
    thresholds: Thresholds
    confidence: Confidence

    @model_validator(mode="after")
    def consistent(self):
        w, t = self.weights, self.thresholds
        if sum(w.model_dump().values()) != 100:
            raise ValueError("Scoring weights must total 100")
        baseline = w.business_need + w.purchase_intent
        funded = baseline + w.budget + w.timeline
        if not (0 < t.warm <= baseline < t.hot <= funded):
            raise ValueError("Thresholds must permit Warm projects and Hot without authority")
        return self

    @property
    def fingerprint(self) -> str:
        raw = json.dumps(self.model_dump(), sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(raw.encode()).hexdigest()


def load_rubric(path: Path | str | None = None) -> Rubric:
    target = Path(path) if path else ROOT / "config/scoring_rubric_v1.json"
    return Rubric.model_validate_json(target.read_text("utf8"))
