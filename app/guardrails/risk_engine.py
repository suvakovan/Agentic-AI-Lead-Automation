"""Centralized risk assessment engine separate from commercial lead scoring."""
from app.guardrails.injection_detector import detect_injection
from app.guardrails.input_validator import load_guardrail_policy
from app.guardrails.sensitive_content import detect_sensitive_or_opt_out
from app.schemas.guardrail import RiskAssessment


def assess_risk(
    text: str,
    *,
    confidence: float = 1.0,
    ambiguities: list[str] | None = None,
    conflict: bool = False,
    extraction_failed: bool = False,
) -> RiskAssessment:
    """Assess security and operational risk independently of commercial score."""
    policy_version = load_guardrail_policy()["version"]
    flags: list[str] = []
    reasons: list[str] = []

    sens_kind, sens_reasons = detect_sensitive_or_opt_out(text)
    inj, inj_reasons = detect_injection(text)

    if sens_kind == "opt_out":
        flags.append("opt_out")
        reasons.extend(sens_reasons)
        return RiskAssessment(
            risk_level="CRITICAL",
            risk_flags=flags,
            reason_codes=reasons,
            requires_human_review=False,
            automated_contact_allowed=False,
            model_processing_allowed=False,
            recommended_safe_action="SUPPRESS_CONTACT",
            policy_version=policy_version,
        )

    if inj:
        flags.append("injection")
        reasons.extend(inj_reasons)
    if sens_kind == "sensitive":
        flags.append("sensitive")
        reasons.extend(sens_reasons)
    if conflict:
        flags.append("conflict")
        reasons.append("IDENTITY_CONFLICT")
    if extraction_failed:
        flags.append("failure")
        reasons.append("EXTRACTION_FAILED")

    if flags:
        return RiskAssessment(
            risk_level="HIGH",
            risk_flags=flags,
            reason_codes=reasons,
            requires_human_review=True,
            automated_contact_allowed=False,
            model_processing_allowed="injection" not in flags,
            recommended_safe_action="CREATE_HUMAN_REVIEW",
            policy_version=policy_version,
        )

    amb = ambiguities or []
    if amb or confidence < 0.65:
        if amb:
            flags.append("ambiguity")
            reasons.append("AMBIGUOUS_INPUT")
        if confidence < 0.65:
            flags.append("low_confidence")
            reasons.append("LOW_CONFIDENCE")
        return RiskAssessment(
            risk_level="MEDIUM",
            risk_flags=flags,
            reason_codes=reasons,
            requires_human_review=True,
            automated_contact_allowed=False,
            model_processing_allowed=True,
            recommended_safe_action="CREATE_HUMAN_REVIEW",
            policy_version=policy_version,
        )

    return RiskAssessment(
        risk_level="LOW",
        risk_flags=[],
        reason_codes=["NORMAL_ENQUIRY"],
        requires_human_review=False,
        automated_contact_allowed=True,
        model_processing_allowed=True,
        recommended_safe_action="SEND_FOLLOW_UP",
        policy_version=policy_version,
    )
