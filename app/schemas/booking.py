"""Validated schemas for conversational meeting booking and calendar availability."""
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class StrictBookingModel(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


BookingState = Literal[
    "NOT_STARTED",
    "INVITATION_SENT",
    "AWAITING_CUSTOMER_REPLY",
    "TIME_REQUESTED",
    "CHECKING_AVAILABILITY",
    "ALTERNATIVES_OFFERED",
    "AWAITING_CONFIRMATION",
    "BOOKING_IN_PROGRESS",
    "CONFERENCE_PENDING",
    "CONFIRMED",
    "SIMULATED_CONFIRMED",
    "RESCHEDULE_REQUESTED",
    "CANCELLED",
    "FAILED",
    "HUMAN_REVIEW",
    "EXPIRED",
]


class AvailabilitySlot(StrictBookingModel):
    start_at: str
    end_at: str
    timezone: str
    display: str


class MeetingRequest(StrictBookingModel):
    lead_id: int = Field(gt=0)
    booking_request_id: str = Field(min_length=1, max_length=100)
    preferred_time_text: str | None = Field(default=None, max_length=200)
    start_at: str | None = None
    timezone: str = Field(default="Asia/Kolkata", min_length=1, max_length=64)
    title: str | None = Field(default=None, max_length=150)


class MeetingReschedule(StrictBookingModel):
    preferred_time_text: str | None = Field(default=None, max_length=200)
    start_at: str | None = None
    timezone: str = Field(default="Asia/Kolkata", min_length=1, max_length=64)
    reason: str = Field(default="Customer requested reschedule", min_length=1, max_length=300)


class MeetingCancel(StrictBookingModel):
    reason: str = Field(default="Cancelled by request", min_length=1, max_length=300)
