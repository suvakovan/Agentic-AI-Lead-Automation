"""One scoring implementation shared by policy, workflow, preview and evaluation."""
from datetime import datetime, timezone

from app.scoring.confidence import assess_confidence, confidence_band
from app.scoring.configuration import Rubric, load_rubric
from app.scoring.explanation import build_questions, build_reason
from app.scoring.rules import classify, resolve_route
from app.scoring.signals import SUPPORTED_SERVICES, analyze_context, evaluate_signals
from app.schemas.scoring import ScoreInput, ScoreResult

SUPPORTED = set(SUPPORTED_SERVICES)


def evaluate(
    data: ScoreInput,
    rubric: Rubric | None = None,
    *,
    at: str | None = None,
) -> ScoreResult:
    """Deterministically score, classify, assess confidence, and route a lead."""
    data = ScoreInput.model_validate(data)
    r = rubric or load_rubric()
    ctx = analyze_context(data, r)
    breakdown = evaluate_signals(data, r, ctx)
    points = sum(s.awarded for s in breakdown)
    tier = classify(points, r, ctx)
    confidence = assess_confidence(data, r, ctx)
    route, flag = resolve_route(data, tier, confidence, r)
    missing = [s.id for s in breakdown if s.missing]
    questions = build_questions(missing, tier, route, flag)
    reason = build_reason(breakdown, tier, ctx)
    return ScoreResult(
        tier=tier,
        points=points,
        confidence=confidence,
        confidence_band=confidence_band(confidence),
        signals=[[s.name, s.awarded] for s in breakdown if s.awarded],
        breakdown=breakdown,
        reason=reason,
        route=route,
        flag=flag,
        questions=questions,
        missing_fields=missing,
        review_required=route == "review",
        rubric_version=r.version,
        configuration_hash=r.fingerprint,
        scored_at=at or datetime.now(timezone.utc).isoformat(),
        budget_confirmed=data.budget_confirmed,
        currency=data.currency,
        extraction_confidence=data.extraction_confidence,
        ambiguities=data.ambiguities,
    )
