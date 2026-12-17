"""Conversation-aware reply classifier distinguishing booking vs qualification updates."""
import re

from app.conversations.conversation_state import ReplyCategory
from app.guardrails.injection_detector import detect_injection
from app.guardrails.sensitive_content import detect_sensitive_or_opt_out

TIME_CUE_RE = re.compile(
    r"\b(?:tomorrow|today|monday|tuesday|wednesday|thursday|friday|saturday|sunday|"
    r"\d{1,2}(?::\d{2})?\s*(?:am|pm)|ist|utc|asia/|afternoon|morning|evening|\d{4}-\d{2}-\d{2})\b",
    re.I,
)
BUDGET_OR_TIMELINE_RE = re.compile(
    r"\b(?:budget|inr|rs\.?|lakh|lac|within\s+\d+\s+(?:days|weeks|months)|founder|owner|ceo|need\s+a)\b|₹",
    re.I,
)


def classify_reply(text: str, *, pending_response_type: str | None = None) -> ReplyCategory:
    """Classify a customer reply while preventing meeting times from overwriting project deadlines."""
    kind, _ = detect_sensitive_or_opt_out(text)
    if kind == "opt_out":
        return "OPT_OUT"
    if detect_injection(text)[0]:
        return "PROMPT_INJECTION"
    if kind == "sensitive":
        lower = text.lower()
        if any(w in lower for w in ("human", "manager", "representative", "agent", "person")):
            return "HUMAN_ASSISTANCE"
        return "COMPLAINT"

    lower = text.lower().strip()
    if re.search(r"\b(?:cancel|call off)\s+(?:the\s+)?(?:meeting|booking|call|appointment)\b", lower):
        return "CANCEL_MEETING"
    if re.search(r"\b(?:reschedule|move|change)\s+(?:the\s+)?(?:meeting|booking|call|slot|time)\b", lower):
        return "RESCHEDULE_MEETING"
    if re.search(r"\b(?:no\s+meeting|not\s+interested\s+in\s+(?:a\s+)?(?:call|meeting)|decline\s+(?:the\s+)?meeting)\b", lower):
        return "REJECT_MEETING"

    if pending_response_type in ("PREFERRED_TIME", "ALTERNATIVE_SLOT") and TIME_CUE_RE.search(lower):
        return "PREFERRED_TIME"

    if BUDGET_OR_TIMELINE_RE.search(lower):
        return "QUALIFICATION_UPDATE"

    if TIME_CUE_RE.search(lower):
        return "PREFERRED_TIME"

    return "UNCLEAR"
