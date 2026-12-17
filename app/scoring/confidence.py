"""Transparent, configurable confidence assessment separate from lead score."""
from typing import Literal

from app.scoring.configuration import Rubric
from app.scoring.signals import SignalContext
from app.schemas.scoring import ScoreInput

ConfidenceBand = Literal["High", "Moderate", "Low"]


def assess_confidence(
    data: ScoreInput, rubric: Rubric, ctx: SignalContext
) -> float:
    """Calculate confidence in [0.0, 1.0] from evidence, extraction reliability, and ambiguities."""
    if ctx.suspended:
        return 0.0
    f = data.facts
    c = rubric.confidence
    if f.intent in ("nonbuyer", "browsing") or f.need == "other":
        confidence = c.cold
    elif ctx.supported and ctx.project:
        populated = sum(x is not None for x in (f.budget_inr, f.timeline_days, f.role))
        confidence = c.base + c.available_field * populated
    else:
        confidence = c.unclear

    if data.extraction_confidence is not None:
        confidence = (
            (1 - c.extraction_weight) * confidence
            + c.extraction_weight * data.extraction_confidence
        )
        confidence = min(confidence, data.extraction_confidence + 0.1)

    confidence = round(
        max(0.0, min(1.0, confidence - c.ambiguity_penalty * len(data.ambiguities))),
        2,
    )
    return confidence


def confidence_band(confidence: float) -> ConfidenceBand:
    """Map a numeric confidence score to High, Moderate, or Low."""
    if confidence >= 0.9:
        return "High"
    if confidence >= 0.65:
        return "Moderate"
    return "Low"
