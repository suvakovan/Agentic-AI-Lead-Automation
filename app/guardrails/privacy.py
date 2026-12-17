"""Centralized PII and credential masking for logs, audits, and safe responses."""
import re
from typing import Any

from app.utils.normalization import EMAIL, PHONE, mask_disclosed_credential


def mask_email(email: str) -> str:
    """Mask email local part while preserving domain for debugging (e.g. a***@example.test)."""
    email = email.strip()
    local, sep, domain = email.partition("@")
    if not sep or not local:
        return "[masked-email]"
    return f"{local[0]}***@{domain}"


def mask_phone(phone: str) -> str:
    """Mask mobile number digits except country prefix and last 4 digits."""
    digits = re.sub(r"\D", "", phone)
    if len(digits) < 4:
        return "[masked-phone]"
    prefix = "+91" if len(digits) >= 10 else ""
    return f"{prefix}******{digits[-4:]}"


def mask_username(handle: str) -> str:
    """Mask Instagram or social handle (e.g. u***r)."""
    clean = handle.strip().lstrip("@")
    if len(clean) <= 2:
        return "***"
    return f"{clean[0]}***{clean[-1]}"


def mask_text(text: str) -> str:
    """Mask emails, phone numbers, and disclosed credentials in free text."""
    masked = mask_disclosed_credential(text)
    if masked == "[redacted credential]":
        return masked
    masked = EMAIL.sub(lambda m: mask_email(m.group(0)), masked)
    masked = PHONE.sub(lambda m: mask_phone(m.group(0)), masked)
    return masked


def sanitize_audit_payload(value: Any) -> Any:
    """Recursively mask PII and credentials in structured audit/error payloads."""
    if isinstance(value, dict):
        sanitized = {}
        for k, v in value.items():
            lk = k.lower()
            if any(secret in lk for secret in ("api_key", "token", "secret", "password", "authorization")):
                sanitized[k] = "[redacted]"
            elif lk == "email" and isinstance(v, str):
                sanitized[k] = mask_email(v)
            elif lk == "phone" and isinstance(v, str):
                sanitized[k] = mask_phone(v)
            elif lk in ("handle", "username") and isinstance(v, str):
                sanitized[k] = mask_username(v)
            else:
                sanitized[k] = sanitize_audit_payload(v)
        return sanitized
    if isinstance(value, list):
        return [sanitize_audit_payload(item) for item in value]
    if isinstance(value, str):
        return mask_text(value)
    return value
