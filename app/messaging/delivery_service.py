"""Unified message delivery service with Phase 7 authorization and idempotency."""
from sqlite3 import Connection

from app.database import repository as repo
from app.guardrails.action_policy import authorize_action
from app.messaging.base import DeliveryProvider
from app.messaging.template_manager import render_template
from app.schemas.guardrail import LogicalAction


class DeliveryService:
    def __init__(
        self,
        provider: DeliveryProvider,
        channel_providers: dict[str, DeliveryProvider] | None = None,
    ) -> None:
        self.provider = provider
        self.channel_providers = channel_providers or {}

    def provider_for(self, channel: str) -> DeliveryProvider:
        return self.channel_providers.get(channel, self.provider)

    def send_templated(
        self,
        db: Connection,
        *,
        lead_id: int,
        conversation_id: int | None,
        channel: str,
        recipient: str | None,
        action: LogicalAction,
        kind: str,
        template_id: str,
        variables: dict[str, object],
        idempotency_key: str,
        subject: str = "Relay AI Consultation",
        bypass_outbox_kind_cap: bool = False,
    ) -> dict:
        existing = db.execute(
            "SELECT * FROM messages WHERE idempotency_key=?", (idempotency_key,)
        ).fetchone()
        if existing is not None:
            return {**dict(existing), "duplicate": True}

        auth = authorize_action(
            db, lead_id, action, kind=kind, reachable=bool(recipient),
            enforce_kind_uniqueness=not bypass_outbox_kind_cap,
        )
        if not auth.allowed:
            repo.audit(db, lead_id, "action", action="suppressed", reason=auth.reason_code)
            return {"delivered": False, "blocked": True,
                    "reason_code": auth.reason_code, "duplicate": False}

        body, spec = render_template(template_id, variables)
        provider = self.provider_for(channel)
        result = provider.send(
            recipient=recipient,
            subject=subject,
            body=body,
            idempotency_key=idempotency_key,
        )
        now = repo.now()
        cur = db.execute(
            """INSERT INTO messages(
                   conversation_id, lead_id, direction, channel, template_id,
                   template_version, content, delivery_status, provider_ref,
                   idempotency_key, attempt_count, created_at
               ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)""",
            (
                conversation_id,
                lead_id,
                "outbound",
                channel,
                spec.template_id,
                spec.version,
                body,
                result.status,
                result.provider_ref,
                idempotency_key,
                1,
                now,
            ),
        )
        if not result.delivered:
            repo.issue(db, lead_id, "delivery", result.error_code or "DeliveryError", 1)
            repo.audit(db, lead_id, "action", action="delivery_failed", reason=result.error_code or "DeliveryError")
        else:
            repo.audit(
                db,
                lead_id,
                "action",
                action=kind,
                delivery=provider.mode,
                provider=provider.name,
                ref=result.provider_ref,
            )
        row = dict(db.execute("SELECT * FROM messages WHERE id=?", (cur.lastrowid,)).fetchone())
        row["delivered"] = result.delivered
        row["blocked"] = False
        row["duplicate"] = False
        return row
