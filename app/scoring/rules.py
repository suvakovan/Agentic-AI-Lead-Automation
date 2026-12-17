"""Commercial classification gates and safety/routing override priority."""
from typing import Literal

from app.scoring.configuration import Rubric
from app.scoring.signals import SignalContext
from app.schemas.scoring import ScoreInput

Tier = Literal["Hot", "Warm", "Cold"]
Route = Literal["invite", "follow_up", "park", "review", "opt_out"]


def classify(points: int, rubric: Rubric, ctx: SignalContext) -> Tier:
    """Assign Hot, Warm, or Cold using both score thresholds and eligibility gates."""
    if not (ctx.supported and ctx.project and not ctx.excluded):
        return "Cold"
    if points >= rubric.thresholds.hot and ctx.funded and ctx.urgent:
        return "Hot"
    return "Warm"


def resolve_route(
    data: ScoreInput,
    tier: Tier,
    confidence: float,
    rubric: Rubric,
) -> tuple[Route, str | None]:
    """Apply safety and operational overrides before standard commercial routing.

    Priority order:
    1. Opt-out
    2. Sensitive enquiry
    3. Prompt injection
    4. Conflicting identity / Extraction failure
    5. Low confidence / Ambiguities / Review hold
    6. Missing contact channel
    7. Standard commercial routing
    """
    f = data.facts
    flag = (
        f.risk
        if f.risk != "normal"
        else data.block
        if data.block in ("conflict", "failure")
        else "low"
        if data.block == "low"
        or data.ambiguities
        or confidence < rubric.thresholds.human_review_confidence
        else "no_contact"
        if not data.reachable
        else data.block
    )
    if flag == "opt_out":
        return "opt_out", flag
    if flag:
        return "review", flag
    return {"Hot": "invite", "Warm": "follow_up", "Cold": "park"}[tier], None
