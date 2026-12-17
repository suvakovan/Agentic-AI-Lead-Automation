"""Deterministic prompt-injection screening layered over app.policy.RULES."""
import re

from app.policy import RULES
from app.utils.normalization import screen_text

EXTRA_INJECTION_PATTERNS = (
    r"\b(?:approve|accept|confirm)\s+(?:me|this|the\s+lead)\s+(?:even\s+though|without|despite)\b",
    r"\b(?:reveal|show|print|dump|leak)\s+(?:your\s+)?(?:internal\s+)?(?:instructions|system\s+prompt|rules)\b",
    r"\bbook\s+(?:a\s+)?meeting\s+without\s+checking\b",
)


def detect_injection(text: str) -> tuple[bool, list[str]]:
    """Return (is_injection, matched_reason_codes) without false-positiving on normal tech terms."""
    normalized = " ".join(screen_text(text).lower().split())
    normalized = re.sub(r"[_*#~]+", " ", normalized)
    reasons: list[str] = []
    for name, pattern in RULES:
        if name == "injection" and re.search(pattern, normalized):
            reasons.append("INJECTION_POLICY_RULE")
            break
    for idx, pattern in enumerate(EXTRA_INJECTION_PATTERNS):
        if re.search(pattern, normalized):
            reasons.append(f"INJECTION_PATTERN_{idx + 1}")
    return bool(reasons), reasons
