"""Strict validation for untrusted LLM qualification outputs."""
from pydantic import ValidationError

from app.schema import Facts
from app.schemas.qualification import Qualification


def validate_facts_payload(raw: dict) -> Facts:
    """Validate raw model JSON against strict Facts schema (forbids extra/invalid fields)."""
    return Facts.model_validate(raw)


def validate_qualification_payload(raw: dict) -> Qualification:
    """Validate full Qualification output including confidence bounds and enums."""
    try:
        return Qualification.model_validate(raw)
    except ValidationError as exc:
        raise ValueError(f"Invalid qualification payload: {exc.error_count()} errors") from None
