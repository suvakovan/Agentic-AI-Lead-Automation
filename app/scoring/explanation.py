"""Template-based explainability and clarification question generation."""
from app.scoring.rules import Route, Tier
from app.scoring.signals import SignalContext
from app.schemas.scoring import Signal


def build_reason(
    breakdown: list[Signal], tier: Tier, ctx: SignalContext
) -> str:
    """Generate a deterministic, evidence-backed explanation without LLM calls."""
    if ctx.excluded:
        return "Commercial scoring suspended by safety or nonbuyer eligibility."
    if not (ctx.supported and ctx.project):
        return "The requested service or purchase intent is unclear."
    reason = " ".join(s.explanation for s in breakdown if s.awarded)
    if tier == "Warm":
        reason += " Funding or timing does not satisfy Hot eligibility."
    return reason


def build_questions(
    missing: list[str],
    tier: Tier,
    route: Route,
    flag: str | None,
) -> list[str]:
    """Select up to two clarification questions for missing commercial fields."""
    if route not in ("review", "follow_up") or flag not in (None, "low", "no_contact"):
        return []
    questions: list[str] = []
    for key, question in (
        ("business_need", "What would you like to build or improve?"),
        ("budget", "What budget range are you considering?"),
        ("timeline", "When would you like to launch?"),
    ):
        if key in missing:
            questions.append(question)
    if not questions and tier == "Warm":
        questions.append("Which part of the project would you like to discuss first?")
    return questions[:2]
