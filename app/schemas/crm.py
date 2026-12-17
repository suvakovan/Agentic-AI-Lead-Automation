"""Validated CRM queries and public projections."""

from typing import Any, Literal

from pydantic import BaseModel, Field, model_validator

from app.schema import Facts
from app.schemas.intake import Metadata, Provided

Tier = Literal["Hot", "Warm", "Cold"]
Source = Literal["website", "instagram", "whatsapp"]
Status = Literal[
    "New", "Qualifying", "Scored", "Followed up", "Invited", "Time requested",
    "Review", "Assigned", "Parked", "Closed", "Opted out",
]
ReviewStatus = Literal["open", "assigned", "resolved", "cancelled"]


class Page(BaseModel):
    page: int = Field(default=1, ge=1, le=10_000_000)
    page_size: int | None = Field(default=None, ge=1, le=200)
    limit: int | None = Field(default=None, ge=1, le=200)
    offset: int | None = Field(default=None, ge=0, le=2_000_000_000)

    @model_validator(mode="after")
    def pagination(self) -> "Page":
        if self.limit and self.page_size:
            raise ValueError("Choose one page size")
        if self.offset is not None and self.page != 1:
            raise ValueError("Choose either page or offset")
        return self

    def bounds(self) -> tuple[int, int]:
        size = self.page_size or self.limit or 50
        return size, self.offset if self.offset is not None else (self.page - 1) * size


class LeadQuery(Page):
    score: Tier | None = None
    classification: Tier | None = None
    source: Source | None = None
    status: Status | None = None
    review_status: ReviewStatus | None = None
    search: str | None = Field(default=None, min_length=1, max_length=100)

    @model_validator(mode="after")
    def consistent_tier(self) -> "LeadQuery":
        if self.score and self.classification and self.score != self.classification:
            raise ValueError("Conflicting classifications")
        return self


class ReviewQuery(Page):
    status: ReviewStatus | None = None
    lead_id: int | None = Field(default=None, gt=0, le=2**63 - 1)


class ErrorQuery(Page):
    resolved: bool | None = None
    stage: str | None = Field(default=None, max_length=50)
    lead_id: int | None = Field(default=None, gt=0, le=2**63 - 1)


class Activity(BaseModel):
    at: str
    step: str
    detail: dict[str, Any]


class Message(BaseModel):
    id: int
    kind: str
    body: str
    channel: Source | None
    state: Literal["pending", "logged", "failed"]
    attempts: int
    retries: int
    idempotency_key: str
    created: str
    delivered_at: str | None


class LeadBase(BaseModel):
    id: int
    source: Source
    score: Tier
    points: int
    status: Status
    owner: str
    updated: str
    opted_out: bool
    outcome: str | None


class LeadListItem(LeadBase):
    need: str | None
    flag: str | None
    sends: int
    review_status: ReviewStatus | None


class LeadDetail(LeadBase):
    created: str
    contact: dict[str, str | None]
    fields: Facts
    decision: dict[str, Any]
    confidence: float = Field(ge=0, le=1)
    reason: str
    preference: str | None
    history: list[Activity]
    messages: list[Message]


class Submission(BaseModel):
    message_type: str
    source_timestamp: str | None
    metadata: Metadata | None
    provided: Provided


class WebhookResult(LeadDetail):
    workflow_id: str
    workflow_status: str
    duplicate: Literal["new", "matched", "conflict", "replay"]
    success: bool
    lead_id: int
    lead_source: Source
    event_id: str
    processing_status: Literal["processed", "conflict"]
    is_duplicate: bool = Field(description="True only for an identical event replay.")
    timestamp: str = Field(description="Original UTC receipt time.")
    correlation_id: str
    next_action: str
    message: str
    submission: Submission | None


class WebhookError(BaseModel):
    success: Literal[False] = False
    detail: str
    correlation_id: str


class ReviewItem(BaseModel):
    lead_id: int
    reason: str
    reviewer: str | None
    status: ReviewStatus
    decision: str | None
    feedback: str | None
    created: str
    resolved_at: str | None


class ErrorItem(BaseModel):
    id: int
    lead_id: int | None
    stage: str
    reason: str
    attempts: int
    retries: int
    resolved: bool
    at: str
    resolved_at: str | None


class Analytics(BaseModel):
    total_leads: int
    by_score: dict[Tier, int]
    by_status: dict[Status, int]
    by_source: dict[Source, int]
    webhook_events: int
    messages_logged: int
    pending_reviews: int
    unresolved_errors: int
    opted_out: int
