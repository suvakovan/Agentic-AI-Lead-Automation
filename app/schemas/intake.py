"""Simulated webhook payloads and the canonical customer submission."""

from datetime import datetime, timezone
from typing import Annotated, Literal

from pydantic import (
    AliasChoices, BaseModel, ConfigDict, Field, StringConstraints,
    field_validator, model_validator,
)

from app.utils.normalization import (
    clean_text, email_address, instagram_handle, mask_disclosed_values, mobile, screen_text,
)

Short = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
Message = Annotated[str, StringConstraints(min_length=1, max_length=4000)]
Budget = Annotated[int, Field(ge=0, le=1_000_000_000)]
Days = Annotated[int, Field(ge=0, le=3650)]
InstagramType = Literal["direct_message", "dm", "comment", "lead_form"]
WebsiteType = Literal["contact_form", "consultation_request", "service_enquiry"]
WhatsAppType = Literal["text", "direct_message"]


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class Contact(Strict):
    name: Short | None = None
    email: Short | None = None
    phone: Short | None = None

    @field_validator("email")
    @classmethod
    def check_mail(cls, value: str | None) -> str | None:
        return email_address(value) if value is not None else None

    @field_validator("phone")
    @classmethod
    def check_phone(cls, value: str | None) -> str | None:
        return mobile(value) if value is not None else None


class Provided(Strict):
    """Customer statements, never model output or scoring instructions."""

    company: Short | None = None
    location: Short | None = None
    service: Short | None = None
    budget_inr: Budget | None = Field(
        default=None, validation_alias=AliasChoices("budget_inr", "budget")
    )
    timeline_days: Days | None = None
    timeline: Short | None = None

    @field_validator("company", "location", "service", "timeline")
    @classmethod
    def clean_optional(cls, value: str | None) -> str | None:
        return (clean_text(value) or None) if value else None


class Metadata(Strict):
    campaign_id: Short | None = None
    form_id: Short | None = None
    post_id: Short | None = None


class Envelope(Strict):
    timestamp: datetime | None = None
    metadata: Metadata | None = None

    @field_validator("timestamp", mode="before")
    @classmethod
    def timestamp_utc(cls, value: object) -> datetime | None:
        if value is None:
            return None
        if isinstance(value, str):
            value = datetime.fromisoformat(value)
        if not isinstance(value, datetime) or value.utcoffset() is None:
            raise ValueError("Expected timestamp with a UTC offset")
        try:
            return value.astimezone(timezone.utc)
        except OverflowError:
            raise ValueError("Invalid timestamp") from None

    @field_validator("mid", "submission_id", check_fields=False)
    @classmethod
    def event_key(cls, value: str) -> str:
        if not value or value != clean_text(value, preserve_joiners=False) or any(
            c.isspace() for c in value
        ):
            raise ValueError("Invalid event ID")
        return value


def validate_message(value: str) -> str:
    if not screen_text(value):
        raise ValueError("Missing message")
    return value


class Form(Contact, Provided):
    message: Message

    _message = field_validator("message")(validate_message)


class Website(Envelope):
    submission_id: Short
    form: Form
    message_type: WebsiteType = Field(
        default="contact_form", validation_alias=AliasChoices("message_type", "form_type")
    )


class Sender(Contact):
    username: Short | None = None

    @field_validator("username")
    @classmethod
    def check_username(cls, value: str | None) -> str | None:
        return instagram_handle(value) if value is not None else None


class Instagram(Envelope):
    mid: Short
    sender: Sender
    text: Message
    message_type: InstagramType = "direct_message"
    form: Provided | None = None

    _message = field_validator("text")(validate_message)

    @model_validator(mode="after")
    def check_format(self) -> "Instagram":
        if self.message_type != "lead_form" and not self.sender.username:
            raise ValueError("Instagram username required")
        if self.message_type != "lead_form" and self.form is not None:
            raise ValueError("Only lead forms support structured answers")
        return self


class WhatsApp(Envelope):
    mid: Short
    sender: Contact
    text: Message
    message_type: WhatsAppType = "text"

    _message = field_validator("text")(validate_message)

    @model_validator(mode="after")
    def check_format(self) -> "WhatsApp":
        if not self.sender.phone:
            raise ValueError("WhatsApp phone number required")
        return self


class Lead(Contact):
    source: Literal["instagram", "website", "whatsapp"]
    key: Short
    handle: Short | None = None
    instagram_scoped_id: Short | None = Field(default=None, exclude=True, repr=False)
    text: Message
    original_text: Message = Field(exclude=True, repr=False)
    message_type: InstagramType | WebsiteType | WhatsAppType
    provided: Provided
    source_timestamp: datetime | None = None
    metadata: Metadata | None = None
    received_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc), exclude=True
    )

    def identities(self) -> dict[str, str]:
        return {k: v for k in ("email", "phone", "handle", "instagram_scoped_id") if (v := getattr(self, k))}

    def interaction(self) -> dict:
        receipt = self.model_dump(
            mode="json", include={"message_type", "provided", "source_timestamp", "metadata"}
        )
        return mask_disclosed_values(receipt)
