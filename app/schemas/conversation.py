"""Validated schemas for multi-turn customer conversation and reply handling."""
from pydantic import BaseModel, ConfigDict, Field


class StrictConversationModel(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class ConversationReplyRequest(StrictConversationModel):
    text: str = Field(min_length=1, max_length=4000)
    channel: str = Field(default="website", min_length=1, max_length=32)
    event_id: str | None = Field(default=None, max_length=100)
