"""Sensitive customer content, opt-out, and disclosed credential screening."""
import re

from app.policy import RULES
from app.utils.normalization import has_disclosed_credential, screen_text

EXTRA_SENSITIVE_RE = re.compile(
    r"\b(?:delete\s+my\s+data|gdpr|privacy\s+request|erase\s+my\s+(?:account|details|info)|"
    r"not\s+delivered|never\s+delivered|dissatisfied|terrible\s+service|"
    r"(?:connect|put)\s+(?:me\s+)?(?:with|through\s+to)\s+(?:your\s+|a\s+|an\s+)?(?:manager|supervisor|human|representative|agent))\b",
    re.I,
)


def detect_sensitive_or_opt_out(text: str) -> tuple[str, list[str]]:
    """Classify text into ('opt_out' | 'sensitive' | 'normal', reason_codes)."""
    normalized = " ".join(screen_text(text).lower().split())
    normalized = re.sub(r"[_*#~]+", " ", normalized)
    for name, pattern in RULES:
        if name == "opt_out" and re.search(pattern, normalized):
            return "opt_out", ["CUSTOMER_OPT_OUT"]
    for name, pattern in RULES:
        if name == "sensitive" and re.search(pattern, normalized):
            return "sensitive", ["SENSITIVE_ENQUIRY"]
    if EXTRA_SENSITIVE_RE.search(normalized):
        return "sensitive", ["SENSITIVE_ENQUIRY"]
    if has_disclosed_credential(text):
        return "sensitive", ["DISCLOSED_CREDENTIAL"]
    return "normal", []
