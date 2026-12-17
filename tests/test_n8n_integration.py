import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from uuid import UUID, uuid4

import httpx
from fastapi import FastAPI, Request
from fastapi.testclient import TestClient
from pydantic import SecretStr

from app.api.n8n import router
from app.config import Settings
from app.engine import Engine
from app.extract import Extractor
from app.schema import Instagram, Website


class N8nIntegrationTests(TestCase):
    def setUp(self):
        self.tmp = TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.engine = Engine(Path(self.tmp.name) / "crm.db", Extractor(mode="offline", settings=Settings()))
        self.config = Settings(n8n_enabled=True, workflow_reviewer_token=SecretStr("staff"),
                               n8n_webhook_secret=SecretStr("webhook"))
        self.payload = {"submission_id": "sample-1", "form": {
            "email": "test@example.test", "message": "I need a website. Budget INR 100000 in 15 days."}}

    def make_client(self, handler, settings=None):
        app = FastAPI()
        @app.middleware("http")
        async def trace(request: Request, call_next):
            request.state.correlation_id = uuid4()
            return await call_next(request)
        app.include_router(router(self.engine, settings or self.config, httpx.MockTransport(handler)))
        return TestClient(app)

    def test_authenticated_roundtrip_and_duplicate(self):
        def handler(request):
            if request.method == "GET":
                return httpx.Response(200)
            self.assertEqual(request.headers["x-relay-webhook-secret"], "webhook")
            UUID(request.headers["x-relay-correlation-id"])
            self.assertEqual(json.loads(request.content)["submission_id"], "sample-1")
            record = self.engine.ingest(Website.model_validate_json(request.content))
            return httpx.Response(200, json={
                "lead_id": record["id"], "event_id": "sample-1", "source": "website",
                "workflow_id": record["workflow_id"], "workflow_status": record["workflow_status"],
                "correlation_id": request.headers["x-relay-correlation-id"], "score": record["score"], "status": record["status"],
                "next_action": "await_meeting_preference", "is_duplicate": record["duplicate"] == "replay"})
        with self.make_client(handler) as client:
            self.assertEqual(client.get("/api/v1/integrations/n8n/status").status_code, 401)
            headers = {"Authorization": "Bearer staff"}
            self.assertTrue(client.get("/api/v1/integrations/n8n/status", headers=headers).json()["reachable"])
            url = "/api/v1/integrations/n8n/website"
            first = client.post(url, json=self.payload, headers=headers)
            second = client.post(url, json=self.payload, headers=headers)
            self.assertEqual((first.status_code, second.status_code), (200, 200))
            self.assertEqual(first.json()["lead_id"], second.json()["lead_id"])
            self.assertTrue(second.json()["is_duplicate"])
            runs = client.get("/api/v1/integrations/n8n/executions", headers=headers).json()
            self.assertEqual([r["status"] for r in runs], ["DUPLICATE", "COMPLETED"])
            self.assertNotIn("test@example.test", json.dumps(runs))

    def test_timeout_and_invalid_receipt_mark_unknown(self):
        def timeout(request):
            raise httpx.ReadTimeout("private", request=request)
        with self.make_client(timeout) as client:
            headers = {"Authorization": "Bearer staff"}
            result = client.post("/api/v1/integrations/n8n/website", json=self.payload, headers=headers)
            self.assertEqual(result.status_code, 504)
            self.assertEqual(client.get("/api/v1/integrations/n8n/executions", headers=headers).json()[0]["status"], "OUTCOME_UNKNOWN")
        with self.make_client(lambda _: httpx.Response(200, json={"bogus": True})) as client:
            result = client.post("/api/v1/integrations/n8n/website", json=self.payload,
                                 headers={"Authorization": "Bearer staff"})
            self.assertEqual(result.status_code, 502)

    def test_untrusted_target_rejected(self):
        settings = self.config.model_copy(update={"n8n_base_url": "http://example.com:5678"})
        with self.make_client(lambda _: httpx.Response(200), settings) as client:
            self.assertEqual(client.get("/api/v1/integrations/n8n/status",
                                        headers={"Authorization": "Bearer staff"}).status_code, 503)

    def test_n8n_auth_failure_is_not_a_staff_login_error(self):
        with self.make_client(lambda _: httpx.Response(401)) as client:
            headers = {"Authorization": "Bearer staff"}
            response = client.post("/api/v1/integrations/n8n/website", json=self.payload, headers=headers)
            self.assertEqual(response.status_code, 502)
            self.assertIn("n8n webhook", response.json()["detail"])

    def test_unverified_workflow_is_not_accepted(self):
        receipt = {"lead_id": 1, "event_id": "sample-1", "source": "website",
                   "workflow_id": str(uuid4()), "workflow_status": "completed",
                   "correlation_id": str(uuid4()), "score": "Hot", "status": "Invited",
                   "next_action": "await_meeting_preference", "is_duplicate": False}
        with self.make_client(lambda _: httpx.Response(200, json=receipt)) as client:
            headers = {"Authorization": "Bearer staff"}
            result = client.post("/api/v1/integrations/n8n/website", json=self.payload, headers=headers)
            self.assertEqual(result.status_code, 502)
            history = client.get("/api/v1/integrations/n8n/executions", headers=headers).json()
            self.assertEqual(history[0]["status"], "OUTCOME_UNKNOWN")
            self.assertIsNone(history[0]["workflow_id"])
            self.assertIsNone(history[0]["lead_id"])

    def test_disabled_and_missing_webhook_secret_fail_closed(self):
        for config in (self.config.model_copy(update={"n8n_enabled": False}),
                       self.config.model_copy(update={"n8n_webhook_secret": SecretStr("")})):
            with self.make_client(lambda _: self.fail("Unexpected HTTP request"), config) as client:
                response = client.post("/api/v1/integrations/n8n/website", json=self.payload,
                                       headers={"Authorization": "Bearer staff"})
                self.assertEqual(response.status_code, 503)

    def test_instagram_payload_and_identity_forwarding(self):
        payload = {"mid": "ig-event-1", "sender": {"username": "demo", "email": "demo@example.test"},
                   "text": "I need a website for my business."}
        def handler(request):
            body = json.loads(request.content)
            self.assertEqual(body["mid"], "ig-event-1")
            self.assertEqual(body["sender"]["email"], "demo@example.test")
            record = self.engine.ingest(Instagram.model_validate(body))
            return httpx.Response(200, json={
                "lead_id": record["id"], "event_id": body["mid"], "source": "instagram",
                "workflow_id": record["workflow_id"], "workflow_status": record["workflow_status"],
                "correlation_id": request.headers["x-relay-correlation-id"], "score": record["score"], "status": record["status"],
                "next_action": "await_customer", "is_duplicate": False})
        with self.make_client(handler) as client:
            response = client.post("/api/v1/integrations/n8n/instagram", json=payload,
                                   headers={"Authorization": "Bearer staff"})
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.json()["source"], "instagram")

    def test_ingestion_accepts_only_valid_correlation_uuid(self):
        from app.main import create
        with TestClient(create(self.engine, settings=Settings(log_level="CRITICAL"))) as client:
            correlation = str(uuid4())
            result = client.post("/webhooks/website", json=self.payload,
                                 headers={"X-Relay-Correlation-ID": correlation})
            self.assertEqual(result.status_code, 200)
            self.assertEqual(result.json()["correlation_id"], correlation)
            payload = {**self.payload, "submission_id": "sample-2"}
            invalid = client.post("/webhooks/website", json=payload,
                                  headers={"X-Relay-Correlation-ID": "not-a-uuid"})
            self.assertEqual(invalid.status_code, 200)
            UUID(invalid.json()["correlation_id"])
