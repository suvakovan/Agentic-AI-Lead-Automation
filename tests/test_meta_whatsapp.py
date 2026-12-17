"""Tests for WhatsApp Cloud API receiver, outbound provider, schemas, and v7 migration."""
from contextlib import closing
from datetime import datetime, timedelta, timezone
import hashlib
import hmac
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import time
from unittest import TestCase
from zoneinfo import ZoneInfo

from fastapi.testclient import TestClient
import httpx
from pydantic import SecretStr

from app.actions.action_router import ActionRouter
from app.config import Settings
from app.database.connection import VERSION, initialize
from app.engine import Engine
from app.extract import Extractor
from app.main import create as create_main_app
from app.messaging.base import pick_recipient
from app.messaging.whatsapp_provider import WhatsAppCloudProvider
from app.meta_whatsapp import create as create_whatsapp_app
from app.schema import Website, WhatsApp, normalize


def _next_business_day_iso(offset_days: int = 1) -> str:
    today = datetime.now(ZoneInfo("Asia/Kolkata")).date()
    candidate = today + timedelta(days=offset_days)
    while candidate.weekday() >= 5:
        candidate += timedelta(days=1)
    return candidate.isoformat()


class WhatsAppProviderAndSchemaTests(TestCase):
    def test_provider_guardrails_and_delivery_paths(self) -> None:
        disabled = WhatsAppCloudProvider(Settings())
        self.assertFalse(disabled.configured)
        res_disabled = disabled.send(
            recipient="+919876543210",
            subject="Relay AI",
            body="Hello",
            idempotency_key="k1",
        )
        self.assertFalse(res_disabled.delivered)
        self.assertEqual(res_disabled.status, "not_configured")

        captured: list[dict] = []

        def ok_handler(request: httpx.Request) -> httpx.Response:
            captured.append(
                {
                    "url": str(request.url),
                    "auth": request.headers.get("authorization"),
                    "body": json.loads(request.content.decode()),
                }
            )
            return httpx.Response(200, json={"messages": [{"id": "wamid.out.123"}]})

        cfg = Settings(
            whatsapp_enabled=True,
            allow_external_sends=True,
            delivery_mode="whatsapp",
            whatsapp_phone_number_id="1511767938697386",
            whatsapp_access_token=SecretStr("test-wa-token"),
        )
        provider = WhatsAppCloudProvider(cfg, transport=httpx.MockTransport(ok_handler))
        self.assertTrue(provider.configured)
        sent = provider.send(
            recipient="+919876543210",
            subject="Relay AI",
            body="Thanks for reaching out!",
            idempotency_key="k2",
        )
        self.assertTrue(sent.delivered)
        self.assertEqual(sent.provider_ref, "wamid.out.123")
        self.assertEqual(sent.status, "sent")
        self.assertEqual(len(captured), 1)
        self.assertEqual(
            captured[0]["url"],
            "https://graph.facebook.com/v22.0/1511767938697386/messages",
        )
        self.assertEqual(captured[0]["auth"], "Bearer test-wa-token")
        self.assertEqual(captured[0]["body"]["to"], "919876543210")
        self.assertEqual(captured[0]["body"]["text"]["body"], "Thanks for reaching out!")

        # Non-2xx response fails safely without raising
        err_provider = WhatsAppCloudProvider(
            cfg,
            transport=httpx.MockTransport(lambda req: httpx.Response(401, json={"error": "bad"})),
        )
        failed = err_provider.send(
            recipient="+919876543210",
            subject="Relay AI",
            body="Hello",
            idempotency_key="k3",
        )
        self.assertFalse(failed.delivered)
        self.assertEqual(failed.error_code, "HTTP_401")

        # Network transport error fails safely
        def net_err(request: httpx.Request) -> httpx.Response:
            raise httpx.ConnectError("offline")

        net_provider = WhatsAppCloudProvider(cfg, transport=httpx.MockTransport(net_err))
        net_failed = net_provider.send(
            recipient="+919876543210",
            subject="Relay AI",
            body="Hello",
            idempotency_key="k4",
        )
        self.assertFalse(net_failed.delivered)
        self.assertEqual(net_failed.error_code, "ConnectError")

    def test_recipient_selection_and_simulated_webhook_v7(self) -> None:
        contact = {"email": "lead@example.test", "phone": "+919876543210", "handle": "lead_ig"}
        self.assertEqual(pick_recipient(contact, "whatsapp"), "+919876543210")
        self.assertEqual(pick_recipient({"email": "only@example.test"}, "whatsapp"), None)
        self.assertEqual(pick_recipient(contact, "website"), "lead@example.test")

        with TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "crm.db"
            cfg = Settings(database_path=str(db_path), mode="offline", log_level="CRITICAL")
            initialize(db_path)
            with closing(sqlite3.connect(db_path)) as db:
                self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0], VERSION)
                self.assertEqual(VERSION, 7)

            with TestClient(create_main_app(settings=cfg)) as client:
                r1 = client.post(
                    "/webhooks/whatsapp",
                    json={
                        "mid": "wa-sim-1",
                        "sender": {"phone": "9876543210", "name": "Asha"},
                        "text": "I need an ecommerce website in 10 days. Budget INR 120000.",
                    },
                )
                self.assertEqual(r1.status_code, 200)
                body1 = r1.json()
                self.assertEqual(body1["source"], "whatsapp")
                self.assertEqual(body1["lead_source"], "whatsapp")
                self.assertEqual(body1["score"], "Hot")

                # Cross-channel match via normalized +91 phone
                r2 = client.post(
                    "/webhooks/website",
                    json={
                        "submission_id": "web-match-1",
                        "form": {
                            "phone": "+91 98765 43210",
                            "message": "Sharing my website form too.",
                        },
                    },
                )
                self.assertEqual(r2.status_code, 200)
                self.assertEqual(r2.json()["lead_id"], body1["lead_id"])
                self.assertEqual(r2.json()["duplicate"], "matched")

                # Non-Indian number is rejected on WhatsApp route
                bad = client.post(
                    "/webhooks/whatsapp",
                    json={
                        "mid": "wa-bad-phone",
                        "sender": {"phone": "+14155552671"},
                        "text": "Hello",
                    },
                )
                self.assertEqual(bad.status_code, 422)

            with closing(sqlite3.connect(db_path)) as db:
                sources = {r[0] for r in db.execute("SELECT source FROM events").fetchall()}
                channels = {r[0] for r in db.execute("SELECT channel FROM outbox").fetchall()}
                self.assertIn("whatsapp", sources)
                self.assertIn("whatsapp", channels)


class MetaWhatsAppWebhookTests(TestCase):
    def setUp(self) -> None:
        self.tmp = TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / "crm.db"
        self.outbound: list[dict] = []
        self.fail_outbound = False

        def transport_handler(request: httpx.Request) -> httpx.Response:
            if self.fail_outbound:
                return httpx.Response(500, json={"error": "upstream"})
            idx = len(self.outbound) + 1
            self.outbound.append(
                {
                    "url": str(request.url),
                    "body": json.loads(request.content.decode()),
                }
            )
            return httpx.Response(200, json={"messages": [{"id": f"wamid.out.{idx}"}]})

        self.transport = httpx.MockTransport(transport_handler)
        self.cfg = Settings(
            database_path=str(self.path),
            mode="offline",
            whatsapp_enabled=True,
            allow_external_sends=True,
            delivery_mode="whatsapp",
            whatsapp_verify_token=SecretStr("verify-wa"),
            whatsapp_app_secret=SecretStr("secret-wa"),
            whatsapp_phone_number_id="1511767938697386",
            whatsapp_access_token=SecretStr("token-wa"),
            log_level="CRITICAL",
        )
        self.client = TestClient(create_whatsapp_app(self.cfg, whatsapp_transport=self.transport))
        self.client.__enter__()
        self.client_open = True
        self.addCleanup(lambda: self.client.__exit__(None, None, None) if self.client_open else None)

    def payload(
        self,
        *,
        wamid: str = "wamid.in.1",
        text: str = "I am the founder. Need a website in 10 days. Budget INR 120000.",
        sender: str = "919876543210",
        name: str = "Ravi Kumar",
        phone_number_id: str = "1511767938697386",
        msg_type: str = "text",
    ) -> dict:
        msg: dict = {
            "from": sender,
            "id": wamid,
            "timestamp": "1749416383",
            "type": msg_type,
        }
        if msg_type == "text":
            msg["text"] = {"body": text}
        return {
            "object": "whatsapp_business_account",
            "entry": [
                {
                    "id": "1657756612814846",
                    "changes": [
                        {
                            "field": "messages",
                            "value": {
                                "messaging_product": "whatsapp",
                                "metadata": {
                                    "display_phone_number": "15556450250",
                                    "phone_number_id": phone_number_id,
                                },
                                "contacts": [{"profile": {"name": name}, "wa_id": sender}],
                                "messages": [msg],
                            },
                        }
                    ],
                }
            ],
        }

    def post(self, data: dict, valid: bool = True):
        body = json.dumps(data).encode()
        signature = hmac.new(b"secret-wa", body, hashlib.sha256).hexdigest() if valid else "0" * 64
        return self.client.post(
            "/webhooks/meta/whatsapp",
            content=body,
            headers={"X-Hub-Signature-256": "sha256=" + signature},
        )

    def wait_until(self, predicate, timeout: float = 10.0) -> None:
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if self.path.exists():
                with closing(sqlite3.connect(self.path)) as db:
                    if predicate(db):
                        return
            time.sleep(0.1)
        self.fail("Timed out waiting for durable WhatsApp worker")

    def test_handshake_signature_statuses_and_deduplication(self) -> None:
        url = "/webhooks/meta/whatsapp"
        params = {"hub.mode": "subscribe", "hub.verify_token": "verify-wa", "hub.challenge": "9876"}
        self.assertEqual(self.client.get(url, params=params).text, "9876")
        self.assertEqual(self.client.get(url, params={**params, "hub.verify_token": "wrong"}).status_code, 403)
        self.assertEqual(self.post(self.payload(), valid=False).status_code, 403)

        # Status webhook (delivered/read receipt) must return 200 without creating events
        status_payload = {
            "object": "whatsapp_business_account",
            "entry": [
                {
                    "id": "1657756612814846",
                    "changes": [
                        {
                            "field": "messages",
                            "value": {
                                "messaging_product": "whatsapp",
                                "metadata": {"phone_number_id": "1511767938697386"},
                                "statuses": [{"id": "wamid.out.1", "status": "delivered"}],
                            },
                        }
                    ],
                }
            ],
        }
        self.assertEqual(self.post(status_payload).status_code, 200)

        # Non-text media is skipped cleanly
        self.assertEqual(self.post(self.payload(wamid="wamid.img", msg_type="image")).status_code, 200)

        # Mismatched phone_number_id and non-Indian phone are rejected
        self.assertEqual(self.post(self.payload(phone_number_id="other")).status_code, 400)
        self.assertEqual(self.post(self.payload(sender="14155552671")).status_code, 400)

        # Valid message + duplicate delivery + conflicting replay
        self.assertEqual(self.post(self.payload()).status_code, 200)
        self.assertEqual(self.post(self.payload()).status_code, 200)
        self.wait_until(lambda db: db.execute("SELECT count(*) FROM events").fetchone()[0] == 1)
        self.assertEqual(self.post(self.payload(text="changed")).status_code, 400)
        self.assertEqual(len(self.outbound), 1)

    def test_two_way_conversation_booking_cancel_and_optout(self) -> None:
        # 1. Inbound Hot enquiry triggers live WhatsApp meeting invitation
        self.assertEqual(self.post(self.payload(wamid="m-hot")).status_code, 200)
        self.wait_until(lambda db: db.execute("SELECT count(*) FROM events").fetchone()[0] == 1)
        self.assertEqual(len(self.outbound), 1)
        self.assertEqual(self.outbound[0]["body"]["to"], "919876543210")
        self.assertIn("Google Meet", self.outbound[0]["body"]["text"]["body"])

        # 2. Inbound slot preference books meeting and sends live WhatsApp confirmation
        slot_day = _next_business_day_iso(1)
        self.assertEqual(
            self.post(self.payload(wamid="m-slot", text=f"{slot_day} 15:00 IST")).status_code,
            200,
        )
        self.wait_until(lambda db: db.execute("SELECT count(*) FROM meetings").fetchone()[0] == 1)
        self.assertEqual(len(self.outbound), 2)
        self.assertIn("confirmed", self.outbound[1]["body"]["text"]["body"].lower())

        # 3. Inbound reschedule updates meeting and sends reschedule confirmation
        resched_day = _next_business_day_iso(2)
        self.assertEqual(
            self.post(
                self.payload(wamid="m-resched", text=f"Reschedule meeting to {resched_day} 16:00 IST")
            ).status_code,
            200,
        )
        self.wait_until(lambda db: len(self.outbound) == 3)
        self.assertIn("rescheduled", self.outbound[2]["body"]["text"]["body"].lower())

        # 4. Inbound cancellation cancels meeting and sends cancellation confirmation
        self.assertEqual(
            self.post(self.payload(wamid="m-cancel", text="Cancel the meeting")).status_code,
            200,
        )
        self.wait_until(
            lambda db: db.execute("SELECT status FROM meetings").fetchone()[0] == "CANCELLED"
        )
        self.assertEqual(len(self.outbound), 4)
        self.assertIn("cancelled", self.outbound[3]["body"]["text"]["body"].lower())

        # 5. Inbound opt-out blocks any further outbound messages
        self.assertEqual(self.post(self.payload(wamid="m-stop", text="STOP")).status_code, 200)
        self.wait_until(
            lambda db: db.execute("SELECT status FROM leads").fetchone()[0] == "Opted out"
        )
        self.assertEqual(len(self.outbound), 4)

    def test_outbound_failure_routes_to_review_and_missing_config_fails_closed(self) -> None:
        self.fail_outbound = True
        self.assertEqual(self.post(self.payload(wamid="m-fail")).status_code, 200)
        self.wait_until(
            lambda db: db.execute("SELECT count(*) FROM errors WHERE stage='delivery'").fetchone()[0] == 1
        )
        with closing(sqlite3.connect(self.path)) as db:
            self.assertEqual(db.execute("SELECT status FROM leads").fetchone()[0], "Review")

        with self.assertRaises(RuntimeError):
            create_whatsapp_app(Settings(database_path=str(self.path)))
