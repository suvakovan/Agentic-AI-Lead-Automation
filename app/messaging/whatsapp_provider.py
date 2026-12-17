"""Meta WhatsApp Cloud API delivery provider."""
import httpx

from app.config import Settings
from app.messaging.base import DeliveryResult


class WhatsAppCloudProvider:
    name = "whatsapp"
    mode = "live"

    def __init__(
        self,
        settings: Settings,
        *,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self.settings = settings
        self._transport = transport

    @property
    def configured(self) -> bool:
        s = self.settings
        return bool(
            s.whatsapp_enabled
            and s.allow_external_sends
            and s.delivery_mode in ("whatsapp", "live")
            and s.whatsapp_phone_number_id.strip()
            and s.whatsapp_access_token.get_secret_value().strip()
        )

    def send(
        self,
        *,
        recipient: str,
        subject: str,
        body: str,
        idempotency_key: str,
    ) -> DeliveryResult:
        if not self.configured:
            return DeliveryResult(
                delivered=False,
                provider=self.name,
                mode=self.mode,
                provider_ref=None,
                status="not_configured",
                error_code="whatsapp_not_configured",
            )
        to_digits = "".join(ch for ch in recipient if ch.isdigit())
        if not to_digits:
            return DeliveryResult(
                delivered=False,
                provider=self.name,
                mode=self.mode,
                provider_ref=None,
                status="failed",
                error_code="invalid_recipient",
            )
        phone_number_id = self.settings.whatsapp_phone_number_id.strip()
        url = (
            f"https://graph.facebook.com/{self.settings.whatsapp_api_version}"
            f"/{phone_number_id}/messages"
        )
        headers = {
            "Authorization": f"Bearer {self.settings.whatsapp_access_token.get_secret_value()}",
            "Content-Type": "application/json",
        }
        payload = {
            "messaging_product": "whatsapp",
            "recipient_type": "individual",
            "to": to_digits,
            "type": "text",
            "text": {"preview_url": False, "body": body[:4096]},
        }
        try:
            with httpx.Client(
                timeout=15.0,
                trust_env=False,
                transport=self._transport,
                follow_redirects=False,
            ) as client:
                response = client.post(url, json=payload, headers=headers)
            if 200 <= response.status_code < 300:
                provider_ref = f"WA-{idempotency_key[:12]}"
                try:
                    data = response.json()
                    if isinstance(data, dict):
                        messages = data.get("messages")
                        if isinstance(messages, list) and messages and isinstance(messages[0], dict):
                            msg_id = messages[0].get("id")
                            if isinstance(msg_id, str) and msg_id:
                                provider_ref = msg_id
                except ValueError:
                    pass
                return DeliveryResult(
                    delivered=True,
                    provider=self.name,
                    mode=self.mode,
                    provider_ref=provider_ref,
                    status="sent",
                )
            return DeliveryResult(
                delivered=False,
                provider=self.name,
                mode=self.mode,
                provider_ref=None,
                status="failed",
                error_code=f"HTTP_{response.status_code}",
            )
        except httpx.HTTPError as exc:
            return DeliveryResult(
                delivered=False,
                provider=self.name,
                mode=self.mode,
                provider_ref=None,
                status="failed",
                error_code=type(exc).__name__,
            )
