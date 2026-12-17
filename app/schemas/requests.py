"""Request bodies for the existing scheduling and review endpoints."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


class TimeRequest(BaseModel):
    when: datetime


class Feedback(BaseModel):
    outcome: Literal["Qualified", "Unqualified", "Unsafe"]
    feedback: str | None = Field(default=None, max_length=1000)


class Assignment(BaseModel):
    reviewer: str = Field(
        default="Sales reviewer", pattern=r"^[a-zA-Z0-9][a-zA-Z0-9 _-]{0,59}$"
    )
