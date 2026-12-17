"""Optional SMTP email provider (disabled unless explicitly configured and authorized)."""
import smtplib
from email.message import EmailMessage

from app.config import Settings
from app.messaging.base import DeliveryResult


class SmtpEmailProvider:
    name = "smtp"
    mode = "live"

    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    @property
    def configured(self) -> bool:
        s = self.settings
        return bool(
            s.delivery_mode == "smtp"
            and s.email_enabled
            and s.allow_external_sends
            and s.smtp_host
            and s.smtp_from_email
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
                error_code="smtp_not_configured",
            )
        msg = EmailMessage()
        msg["From"] = self.settings.smtp_from_email
        msg["To"] = recipient
        msg["Subject"] = subject
        msg["X-Idempotency-Key"] = idempotency_key
        msg.set_content(body)
        try:
            with smtplib.SMTP(self.settings.smtp_host, self.settings.smtp_port, timeout=15) as client:
                client.starttls()
                if self.settings.smtp_username:
                    client.login(
                        self.settings.smtp_username,
                        self.settings.smtp_password.get_secret_value(),
                    )
                client.send_message(msg)
            return DeliveryResult(
                delivered=True,
                provider=self.name,
                mode=self.mode,
                provider_ref=f"SMTP-{idempotency_key[:12]}",
                status="sent",
            )
        except Exception as exc:
            return DeliveryResult(
                delivered=False,
                provider=self.name,
                mode=self.mode,
                provider_ref=None,
                status="failed",
                error_code=type(exc).__name__,
            )
