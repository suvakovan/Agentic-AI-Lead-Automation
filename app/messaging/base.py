"""Common message delivery provider interface."""
from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class DeliveryResult:
    delivered: bool
    provider: str
    mode: str
    provider_ref: str | None
    status: str
    error_code: str | None = None


class DeliveryProvider(Protocol):
    name: str
    mode: str

    def send(
        self,
        *,
        recipient: str,
        subject: str,
        body: str,
        idempotency_key: str,
    ) -> DeliveryResult: ...


def pick_recipient(contact: dict[str, str | None], channel: str | None = None) -> str | None:
    """Select the channel-appropriate contact identifier without leaking cross-channel fallbacks."""
    if channel == "whatsapp":
        return contact.get("phone")
    return next((contact.get(k) for k in ("email", "phone", "handle") if contact.get(k)), None)
