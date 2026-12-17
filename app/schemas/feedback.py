"""Human feedback and outcome tracking schemas."""
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class StrictFeedbackModel(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


CustomerOutcome = Literal[
    "MEETING_BOOKED",
    "MEETING_COMPLETED",
    "QUALIFIED",
    "CONVERTED",
    "NOT_INTERESTED",
    "LOST",
    "INVALID_LEAD",
    "NO_RESPONSE",
    "UNKNOWN",
]


class FeedbackCreate(StrictFeedbackModel):
    human_classification: Literal["Hot", "Warm", "Cold"]
    feedback_type: str = Field(min_length=1, max_length=64)
    feedback_reason: str = Field(min_length=1, max_length=500)
    customer_outcome: CustomerOutcome = "UNKNOWN"
