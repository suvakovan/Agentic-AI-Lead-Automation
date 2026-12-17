import hashlib
import hmac
import json
import sqlite3
import time
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from fastapi.testclient import TestClient
from pydantic import SecretStr

from app.config import Settings
from app.meta_instagram import create


class MetaWebhookTests(TestCase):
    def setUp(self):
        self.tmp = TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / "crm.db"
        self.cfg = Settings(database_path=str(self.path), mode="offline",
                            meta_verify_token=SecretStr("verify-test"),
                            meta_app_secret=SecretStr("secret-test"),
                            meta_instagram_account_id="account-1")
        self.client = TestClient(create(self.cfg))
        self.client.__enter__()
        self.client_open = True
        self.addCleanup(lambda: self.client.__exit__(None, None, None) if self.client_open else None)

    def payload(self, mid="m1", text="I need a website", sender="customer-1"):
        return {"object": "instagram", "entry": [{"id": "account-1", "messaging": [
            {"sender": {"id": sender}, "recipient": {"id": "account-1"},
             "timestamp": 1700000000000, "message": {"mid": mid, "text": text}}]}]}

    def post(self, data, valid=True):
        body = json.dumps(data).encode()
        signature = hmac.new(b"secret-test", body, hashlib.sha256).hexdigest() if valid else "0" * 64
        return self.client.post("/webhooks/meta/instagram", content=body,
                                headers={"X-Hub-Signature-256": "sha256=" + signature})

    def wait_events(self, count):
        for _ in range(100):
            with closing(sqlite3.connect(self.path)) as db:
                if db.execute("SELECT count(*) FROM events").fetchone()[0] == count:
                    return
            time.sleep(.1)
        self.fail("Timed out waiting for durable processing")

    def test_handshake_signature_deduplication_and_identity(self):
        url = "/webhooks/meta/instagram"
        params = {"hub.mode": "subscribe", "hub.verify_token": "verify-test", "hub.challenge": "123"}
        self.assertEqual(self.client.get(url, params=params).text, "123")
        self.assertEqual(self.client.get(url, params={**params, "hub.verify_token": "bad"}).status_code, 403)
        self.assertEqual(self.post(self.payload(), False).status_code, 403)
        self.assertEqual(self.post(self.payload()).status_code, 200)
        self.assertEqual(self.post(self.payload()).status_code, 200)
        self.wait_events(1)
        self.assertEqual(self.post(self.payload(text="changed")).status_code, 400)
        self.assertEqual(self.post(self.payload(mid="m2", text="Budget INR 100000")).status_code, 200)
        self.wait_events(2)
        with closing(sqlite3.connect(self.path)) as db:
            self.assertEqual(db.execute("SELECT count(*) FROM leads").fetchone()[0], 1)

    def test_echo_unsupported_and_unknown_account(self):
        payload = self.payload()
        payload["entry"][0]["messaging"][0]["message"]["is_echo"] = True
        self.assertEqual(self.post(payload).status_code, 200)
        with closing(sqlite3.connect(self.path)) as db:
            self.assertEqual(db.execute("SELECT count(*) FROM events").fetchone()[0], 0)
        payload["entry"][0]["id"] = "other"
        self.assertEqual(self.post(payload).status_code, 400)

    def test_multi_event_delivery_and_retry_after_restart(self):
        payload = self.payload()
        first = payload["entry"][0]["messaging"][0]
        second = self.payload("m2", "My budget is INR 50000")["entry"][0]["messaging"][0]
        payload["entry"][0]["messaging"] = [first, second]
        self.assertEqual(self.post(payload).status_code, 200)
        self.wait_events(2)
        self.client.__exit__(None, None, None)
        self.client_open = False
        with TestClient(create(self.cfg)) as restarted:
            body = json.dumps(payload).encode()
            signature = hmac.new(b"secret-test", body, hashlib.sha256).hexdigest()
            response = restarted.post("/webhooks/meta/instagram", content=body,
                                      headers={"X-Hub-Signature-256": "sha256=" + signature})
            self.assertEqual(response.status_code, 200)
        with closing(sqlite3.connect(self.path)) as db:
            self.assertEqual(db.execute("SELECT count(*) FROM events").fetchone()[0], 2)

    def test_missing_configuration_fails_closed(self):
        with self.assertRaises(RuntimeError):
            create(Settings(database_path=str(self.path)))
