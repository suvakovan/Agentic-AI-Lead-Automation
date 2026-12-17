"""Signal definitions and deterministic point evaluation."""
from dataclasses import dataclass

from app.scoring.configuration import Rubric
from app.schemas.scoring import ScoreInput, Signal

SUPPORTED_SERVICES = frozenset(
    {"website", "app", "automation", "chatbot", "analytics", "cloud"}
)


@dataclass(frozen=True)
class SignalContext:
    """Intermediate boolean eligibility flags shared by signals and rules."""

    supported: bool
    project: bool
    suspended: bool
    excluded: bool
    funded: bool
    urgent: bool


def analyze_context(data: ScoreInput, rubric: Rubric) -> SignalContext:
    """Compute eligibility flags from validated scoring inputs and rubric."""
    f = data.facts
    supported = f.need in SUPPORTED_SERVICES
    project = f.intent == "project"
    suspended = f.risk != "normal" and not (supported and project)
    excluded = suspended or f.intent in ("browsing", "nonbuyer") or f.need == "other"
    funded = (
        data.budget_confirmed
        and data.currency == rubric.currency
        and f.budget_inr is not None
        and f.budget_inr >= rubric.minimum_budget
    )
    urgent = f.timeline_days is not None and f.timeline_days <= rubric.urgent_timeline_days
    return SignalContext(
        supported=supported,
        project=project,
        suspended=suspended,
        excluded=excluded,
        funded=funded,
        urgent=urgent,
    )


def evaluate_signals(
    data: ScoreInput, rubric: Rubric, ctx: SignalContext
) -> list[Signal]:
    """Evaluate all five weighted scoring signals deterministically."""
    f = data.facts
    budget_note = (
        f"Confirmed {rubric.currency} funding meets {rubric.minimum_budget}."
        if ctx.funded
        else (
            f"Budget provided in {data.currency}; requires {rubric.currency} confirmation."
            if f.budget_inr is not None and data.currency and data.currency != rubric.currency
            else f"Confirmed {rubric.currency} funding does not meet the threshold."
        )
    )
    definitions = [
        (
            "business_need",
            "Service fit",
            ctx.supported,
            f.need,
            "Supported service requirement."
            if ctx.supported
            else "Supported service is unknown or absent.",
        ),
        (
            "budget",
            "Project funding",
            ctx.funded,
            f.budget_inr,
            budget_note,
        ),
        (
            "timeline",
            "Project deadline",
            ctx.urgent,
            f.timeline_days,
            f"Explicit deadline within {rubric.urgent_timeline_days} days."
            if ctx.urgent
            else "No qualifying deadline.",
        ),
        (
            "purchase_intent",
            "Project intent",
            ctx.project,
            None if f.intent == "unclear" else f.intent,
            "Genuine purchase intent."
            if ctx.project
            else "Genuine purchase intent is not established.",
        ),
        (
            "decision_authority",
            "Decision-maker",
            f.role == "decision_maker",
            f.role,
            "Purchasing authority is confirmed."
            if f.role == "decision_maker"
            else "Purchasing authority is not confirmed.",
        ),
    ]
    breakdown: list[Signal] = []
    for key, name, eligible, evidence, explanation in definitions:
        maximum = getattr(rubric.weights, key)
        awarded = maximum if eligible and not ctx.excluded else 0
        missing = evidence is None
        breakdown.append(
            Signal(
                id=key,
                name=name,
                maximum=maximum,
                awarded=awarded,
                evidence=evidence,
                result="awarded" if awarded else "missing" if missing else "not_eligible",
                explanation=(
                    "Commercial scoring suspended by safety or nonbuyer eligibility."
                    if ctx.excluded
                    else explanation
                ),
                missing=missing,
            )
        )
    return breakdown
