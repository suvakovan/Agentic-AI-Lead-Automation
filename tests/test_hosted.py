"""Exercise the same hosted gateway locally with disposable credentials, assets and CRM."""

import hashlib
import hmac
import json
import secrets
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from fastapi.testclient import TestClient
from app.config import Settings
from app.hosted import Gateway, WA

BASE = "https://relay.example.test"
FORM = {"Origin": BASE}


class HostedTest(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        (self.folder / "index.html").write_text("React test shell")
        self.password = secrets.token_urlsafe(32)
        self.staff = secrets.token_urlsafe(32)
        self.verify = secrets.token_urlsafe(32)
        self.secret = secrets.token_hex(32)
        self.cfg = Settings(
            app_env="demo",
            mode="offline",
            database_path=str(self.folder / "demo.db"),
            workflow_reviewer_token=self.staff,
            whatsapp_verify_token=self.verify,
            whatsapp_app_secret=self.secret,
            whatsapp_phone_number_id="123456789",
        )

    def client(self, settings=None):
        return TestClient(Gateway(settings or self.cfg, self.password, self.folder), base_url=BASE)

    def test_private_session(self):
        with self.client() as c:
            self.assertEqual(c.get("/healthz").json(), {"status": "ok"})
            page = c.get("/")
            self.assertIn("Sign in", page.text)
            self.assertNotIn(self.password, page.text)
            self.assertNotIn(self.staff, page.text)
            for path in [
                "/leads",
                "/api/v1/evaluation/summary",
                "/docs",
                "/openapi.json",
                "/api/demo",
            ]:
                r = c.get(
                    path,
                    headers={"relay.staff_session": "true", "Authorization": "Bearer " + self.staff},
                )
                self.assertEqual(r.status_code, 401)
            self.assertEqual(
                c.post("/session/login", data={"password": self.password}).status_code, 403
            )
            self.assertEqual(
                c.post("/session/login", headers=FORM, data={"password": "wrong"}).status_code, 401
            )
            r = c.post(
                "/session/login",
                headers=FORM,
                data={"password": self.password},
                follow_redirects=False,
            )
            self.assertEqual(r.status_code, 303)
            self.assertIn("HttpOnly", r.headers["set-cookie"])
            self.assertIn("Secure", r.headers["set-cookie"])
            self.assertIn("React test shell", c.get("/leads", headers={"accept": "text/html"}).text)
            self.assertEqual(c.get("/leads").status_code, 200)
            self.assertEqual(c.get("/api/v1/evaluation/summary").status_code, 200)
            self.assertEqual(c.get("/api/v1/settings/runtime").json()["mode"], "offline")
            self.assertEqual(
                c.post("/webhooks/website", headers={"origin": "https://wrong.example"}).status_code,
                403,
            )
            data = {
                "submission_id": "demo",
                "form": {
                    "message": "Need a website in 15 days. Budget INR 150000.",
                    "email": "buyer@example.test",
                },
            }
            for _ in range(2):
                result = c.post("/webhooks/website", json=data, headers=FORM)
                self.assertEqual(result.status_code, 200)
            self.assertEqual(result.json()["duplicate"], "replay")
            c.post("/session/logout", headers=FORM)
            self.assertEqual(c.get("/leads").status_code, 401)
        with self.client() as fresh:
            fresh.post("/session/login", headers=FORM, data={"password": self.password})
            self.assertEqual(len(fresh.get("/leads").json()), 1)

    def test_meta_verification_and_disabled_receiver(self):
        with self.client() as c:
            q = {"hub.mode": "subscribe", "hub.challenge": "003207", "hub.verify_token": self.verify}
            self.assertEqual(c.get(WA, params=q).text, "003207")
            q["hub.verify_token"] = "bad"
            self.assertEqual(c.get(WA, params=q).status_code, 403)
            self.assertEqual(c.post(WA, json={}).status_code, 503)

    def test_signed_receiver(self):
        with self.client(self.cfg.model_copy(update={"whatsapp_enabled": True})) as c:
            raw = json.dumps({"object": "whatsapp_business_account", "entry": []}).encode()
            sig = hmac.new(self.secret.encode(), raw, hashlib.sha256).hexdigest()
            self.assertEqual(c.post(WA, content=raw).status_code, 403)
            r = c.post(WA, content=raw, headers={"x-hub-signature-256": "sha256=" + sig})
            self.assertEqual(r.status_code, 200)

    def test_public_assessment(self):
        gateway = Gateway(self.cfg, self.password, self.folder, public_demo=True)
        with TestClient(gateway, base_url=BASE) as client:
            self.assertIn("React test shell", client.get("/").text)
            self.assertEqual(client.get("/leads").status_code, 200)
            self.assertEqual(client.get("/api/v1/evaluation/summary").status_code, 200)
            self.assertNotIn(self.staff, client.get("/").text)
            self.assertEqual(client.post(WA, json={}).status_code, 503)

    def test_config_fails_closed(self):
        with self.assertRaises(RuntimeError):
            Gateway(self.cfg, "", self.folder)
        with self.assertRaises(RuntimeError):
            self.client(self.cfg.model_copy(update={"allow_external_sends": True}))
