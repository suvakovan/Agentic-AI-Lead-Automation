"""Pure intake helpers. No network, storage, or model calls."""

import re
import unicodedata
from typing import Any

EMAIL = re.compile(r"[\w.+-]+@[\w.-]+\.[a-zA-Z]{2,}")
PHONE = re.compile(r"(?<!\d)(?:\+?91[ -]?|0)?[6-9](?:[ -]?[0-9]){9}(?!\d)")
USERNAME = re.compile(r"@?[a-zA-Z0-9._]{1,30}")


def clean_text(value: str, *, preserve_joiners: bool = True) -> str:
    """Keep meaningful Indic/emoji joiners, line breaks and internal spacing."""
    value = unicodedata.normalize("NFC", value.replace("\r\n", "\n").replace("\r", "\n"))
    keep = "\u200c\u200d" if preserve_joiners else ""
    return "".join(
        c for c in value
        if c in keep or c in "\n\t" or unicodedata.category(c) not in {"Cc", "Cf", "Cs"}
    ).strip()


def screen_text(value: str) -> str:
    return clean_text(unicodedata.normalize("NFKC", value), preserve_joiners=False)


CREDENTIAL = re.compile(
    r"(?:\b(?:api[ _-]?key|access[ _-]?token|password|client[ _-]?secret)"
    r"\s*[:=]\s*\S+|\bbearer\s+[a-z0-9._~+/-]{8,}|"
    r"\b(?:nvapi-|gsk_|sk-(?:proj-)?)[a-z0-9_-]{16,})", re.I
)


def has_disclosed_credential(value: str) -> bool:
    return bool(CREDENTIAL.search(screen_text(value)))


def mask_disclosed_credential(value: str) -> str:
    # Drop the entire value so punctuation and wrapped secrets cannot leak a suffix.
    return "[redacted credential]" if has_disclosed_credential(value) else value


def mask_disclosed_values(value: Any) -> Any:
    if isinstance(value, dict):
        return {k: mask_disclosed_values(v) for k, v in value.items()}
    if isinstance(value, list):
        return [mask_disclosed_values(v) for v in value]
    if isinstance(value, str):
        return mask_disclosed_credential(value)
    return value


def email_address(value: str) -> str:
    value = value.strip().lower()
    local, _, domain = value.partition("@")
    if (
        not EMAIL.fullmatch(value) or len(local) > 64 or len(value) > 100
        or local.startswith(".") or local.endswith(".") or ".." in local
        or any(not re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", label)
               for label in domain.split("."))
    ):
        raise ValueError("Invalid email")
    return value


def mobile(value: str) -> str:
    value = value.strip()
    if not PHONE.fullmatch(value):
        raise ValueError("Expected an Indian mobile number")
    return "+91" + re.sub(r"\D", "", value)[-10:]


def instagram_handle(value: str) -> str:
    value = value.strip()
    handle = value.removeprefix("@").lower()
    if not USERNAME.fullmatch(value) or handle.startswith(".") or handle.endswith(".") or ".." in handle:
        raise ValueError("Invalid Instagram username")
    return handle


def literal_contacts(text: str) -> dict[str, str]:
    """Use only unambiguous literal contacts. Ignore invalid prose fragments."""
    result = {}
    for field, pattern, normalize in (
        ("email", EMAIL, email_address), ("phone", PHONE, mobile)
    ):
        found = set()
        for match in pattern.finditer(text):
            if field == "phone" and re.search(
                r"(?:budget|inr|rs\.?|₹)\s*[:=]?\s*$", text[:match.start()], re.I
            ):
                continue
            try:
                found.add(normalize(match.group()))
            except ValueError:
                continue
        if len(found) == 1:
            result[field] = found.pop()
    return result
