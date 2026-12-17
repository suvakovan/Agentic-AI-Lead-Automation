"""Multi-layer input validation and internal-field protection."""
import json
import re
from pathlib import Path
from typing import Any

from app.config import ROOT
from app.utils.normalization import clean_text, screen_text

DEFAULT_POLICY_PATH = ROOT / "config" / "guardrail_policy.json"
HTML_TAG_RE = re.compile(r"<[^>]+>")
URL_RE = re.compile(r"https?://\S+", re.I)


def load_guardrail_policy(path: Path | None = None) -> dict[str, Any]:
    target = path or DEFAULT_POLICY_PATH
    return json.loads(target.read_text("utf8"))


def find_forbidden_fields(payload: Any, forbidden: set[str] | None = None) -> list[str]:
    """Recursively detect customer-supplied internal fields in a JSON payload."""
    blocked = forbidden or set(load_guardrail_policy()["forbidden_internal_fields"])
    found: list[str] = []
    if isinstance(payload, dict):
        for key, value in payload.items():
            if key in blocked:
                found.append(key)
            found.extend(find_forbidden_fields(value, blocked))
    elif isinstance(payload, list):
        for item in payload:
            found.extend(find_forbidden_fields(item, blocked))
    return sorted(set(found))


def sanitize_untrusted_text(text: str, *, max_length: int = 4000) -> str:
    """Normalize Unicode while preserving legitimate multilingual text and stripping HTML tags."""
    cleaned = clean_text(text)
    cleaned = HTML_TAG_RE.sub(" ", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    if not screen_text(cleaned):
        raise ValueError("Empty or invalid message after sanitization.")
    if len(cleaned) > max_length:
        raise ValueError(f"Message exceeds maximum length of {max_length} characters.")
    return cleaned


def extract_urls(text: str) -> list[str]:
    """Return untrusted URLs found in customer text for safe inspection without fetching."""
    return URL_RE.findall(text)
