"""Build the application-owned part of a qualification from verified facts."""

from app.agents.evidence import Signals
from app.policy import SERVICES
from app.schema import Facts
from app.schemas.qualification import Qualification


def assess(facts: Facts, signals: Signals, *, threshold: float, retries: int,
           failed: bool, invalid: int) -> Qualification:
    missing = [k for k in ("need", "budget_inr", "timeline_days", "role")
               if getattr(facts, k) is None]
    if facts.intent == "unclear":
        missing.append("intent")
    safe = facts.risk == "normal" and not failed
    evidence = {}
    for key, name in (("budget", "budget_inr"), ("timeline", "timeline_days"),
                      ("authority", "role"), ("service", "need")):
        if key in signals.quotes and getattr(facts, name) is not None and (
            getattr(facts, name) == getattr(signals.facts, name)
        ):
            evidence[key] = signals.quotes[key]
    for key in ("company", "location"):
        if value := getattr(facts, key):
            evidence[key] = value
    service = SERVICES.get(facts.need, "project")
    questions = []
    if safe and facts.need != "other" and facts.intent not in ("nonbuyer", "browsing"):
        if not facts.need:
            questions.append("What would you like to build or improve?")
        if facts.budget_inr is None:
            questions.append(f"What budget range are you considering for the {service}?")
        elif "unconfirmed_currency" in signals.issues:
            questions.append("Which currency is the project budget in?")
        if facts.timeline_days is None:
            questions.append(f"When would you like the {service} to go live?")
        if not facts.role:
            questions.append("Who will approve this project?")

    confidence = 0.35 + 0.2 * bool(facts.need) + 0.15 * (facts.intent != "unclear")
    confidence += 0.1 * sum(getattr(facts, k) is not None for k in (
        "budget_inr", "timeline_days", "role"
    ))
    if missing:
        confidence = min(confidence, 0.89)
    if facts.intent in ("browsing", "nonbuyer"):
        confidence = 0.8
    confidence -= 0.12 * len(signals.issues) + 0.02 * retries + 0.04 * invalid
    confidence = round(max(0.0, min(1.0, confidence)), 2) if safe else 0.0
    days = facts.timeline_days
    flags = [] if facts.risk == "normal" else [facts.risk]
    if failed:
        flags.append("extraction_failed")
    ambiguous = bool(set(signals.issues) - {"vague_timeline"})
    return Qualification(
        **facts.model_dump(),
        project_description=signals.description if "service" in evidence else None,
        budget_currency="INR" if facts.budget_inr is not None and signals.confirmed_inr else None,
        budget_min=facts.budget_inr if signals.upper and "budget" in evidence else None,
        budget_max=signals.upper if "budget" in evidence else None,
        timeline_description=evidence.get("timeline"),
        decision_maker=None if not facts.role else facts.role == "decision_maker",
        decision_maker_role=signals.title if "authority" in evidence else None,
        urgency=None if days is None else "high" if days <= 30 else "medium" if days <= 90 else "low",
        missing_fields=missing, clarification_questions=questions[:2],
        risk_flags=flags, extraction_confidence=confidence,
        supporting_evidence=evidence, ambiguities=signals.issues,
        review_required=facts.risk != "opt_out" and (
            not safe or ambiguous or confidence < threshold
        ),
    )
