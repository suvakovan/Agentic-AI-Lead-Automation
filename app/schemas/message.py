"""Validated schemas for approved message templates, delivery, and follow-ups."""
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class StrictMessageModel(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class MessagePreviewRequest(StrictMessageModel):
    template_id: str = Field(min_length=1, max_length=64)
    variables: dict[str, Any] = Field(default_factory=dict)
    language: str = Field(default="en", min_length=2, max_length=16)


class CancelFollowupRequest(StrictMessageModel):
    reason: str = Field(default="Cancelled by staff", min_length=1, max_length=200)
