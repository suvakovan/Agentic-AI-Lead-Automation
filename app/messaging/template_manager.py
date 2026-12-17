"""Versioned, validated message template engine."""
import re
from dataclasses import dataclass
from pathlib import Path

from app.config import ROOT

TEMPLATES_DIR = ROOT / "templates"
UNRESOLVED_RE = re.compile(r"\{[a-zA-Z0-9_]+\}")
UNSAFE_CLAIM_RE = re.compile(
    r"(?:\b(?:guaranteed\s+roi|100%\s+guarantee|special\s+discount|meet\.google\.com/fake)\b)",
    re.I,
)


@dataclass(frozen=True)
class TemplateSpec:
    template_id: str
    version: str
    purpose: str
    category: str
    required_vars: tuple[str, ...]
    filename: str
    language: str = "en"


REGISTRY: dict[str, TemplateSpec] = {
    "meeting_invitation": TemplateSpec(
        "meeting_invitation", "1.0.0", "Hot lead consultation invitation", "transactional", ("service",), "meeting_invitation.txt"
    ),
    "meeting_confirmation": TemplateSpec(
        "meeting_confirmation", "1.0.0", "Meeting confirmation", "transactional", ("service", "slot_display", "timezone", "booking_ref", "meeting_note"), "meeting_confirmation.txt"
    ),
    "meeting_reschedule": TemplateSpec(
        "meeting_reschedule", "1.0.0", "Meeting rescheduling", "transactional", ("service", "slot_display", "timezone", "booking_ref", "meeting_note"), "meeting_reschedule.txt"
    ),
    "meeting_cancellation": TemplateSpec(
        "meeting_cancellation", "1.0.0", "Meeting cancellation", "transactional", ("booking_ref",), "meeting_cancellation.txt"
    ),
    "warm_followup": TemplateSpec(
        "warm_followup", "1.0.0", "Warm lead follow-up", "marketing", ("service", "questions"), "warm_followup.txt"
    ),
    "clarification": TemplateSpec(
        "clarification", "1.0.0", "Missing information clarification", "marketing", ("service", "questions"), "clarification.txt"
    ),
    "nurture": TemplateSpec(
        "nurture", "1.0.0", "Optional Cold lead nurture", "marketing", (), "nurture.txt"
    ),
    "slot_alternatives": TemplateSpec(
        "slot_alternatives", "1.0.0", "Alternative slot suggestion", "transactional", ("timezone", "alternatives"), "slot_alternatives.txt"
    ),
    "handover": TemplateSpec(
        "handover", "1.0.0", "Human handover acknowledgement", "transactional", (), "handover.txt"
    ),
}


def render_template(
    template_id: str,
    variables: dict[str, object],
    *,
    templates_dir: Path | None = None,
) -> tuple[str, TemplateSpec]:
    if template_id not in REGISTRY:
        raise ValueError(f"Unknown template_id: {template_id}")
    spec = REGISTRY[template_id]
    missing = [k for k in spec.required_vars if not str(variables.get(k, "")).strip()]
    if missing:
        raise ValueError(f"Missing required template variables: {', '.join(missing)}")

    safe_vars: dict[str, str] = {}
    for k, v in variables.items():
        text = str(v)
        if "{" in text or "}" in text:
            raise ValueError(f"Template syntax not permitted in variable: {k}")
        if UNSAFE_CLAIM_RE.search(text):
            raise ValueError(f"Unsupported claim detected in variable: {k}")
        safe_vars[k] = text

    raw = ((templates_dir or TEMPLATES_DIR) / spec.filename).read_text("utf8").strip()
    rendered = raw.format(**safe_vars)
    if UNRESOLVED_RE.search(rendered):
        raise ValueError("Unresolved template placeholder after rendering")
    return rendered, spec
