"""Phase 3 contract, privacy, adapter and concurrency tests, all offline."""

import json
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing, redirect_stderr, redirect_stdout
from datetime import datetime, timedelta
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock, patch
from uuid import UUID

from fastapi.testclient import TestClient

from app.config import ROOT, Settings
from app.database.repository import pack
from app.engine import Engine
from app.extract import digest
from app.main import create
from app.schema import Instagram, Website, normalize
from scripts.simulate_webhooks import simulate

IG = "/webhooks/instagram"
WEB = "/webhooks/website"


def fixture(name: str) -> dict:
    return json.loads((ROOT / "samples" / f"{name}.json").read_text("utf8"))


def web(key: str, text: str = "We need a website.", **fields: object) -> dict:
    return {"submission_id": key, "form": {"message": text, **fields}}


class WebhookTests(TestCase):
    def setUp(self) -> None:
        tmp = self.enterContext(TemporaryDirectory())
        self.db = Path(tmp) / "crm.db"
        self.engine = Engine(self.db, max_attempts=2)
        self.client = self.enterContext(
            TestClient(create(self.engine, settings=Settings(log_level="CRITICAL")))
        )

    def submit(self, url: str, payload: dict, expected: int = 200) -> dict:
        response = self.client.post(url, json=payload)
        self.assertEqual(response.status_code, expected)
        body = response.json()
        self.assertEqual(response.headers["x-correlation-id"], body["correlation_id"])
        self.assertEqual(UUID(body["correlation_id"]).version, 4)
        self.assertEqual(body["success"], expected == 200)
        return body

    def test_original_instagram_payload(self) -> None:
        row = self.submit(IG, fixture("instagram/direct_message"))
        self.assertEqual(row["id"], row["lead_id"])
        self.assertEqual(row["event_id"], "ig_msg_001")
        self.assertEqual(row["submission"]["message_type"], "direct_message")
        self.assertEqual(row["status"], self.engine.get(row["id"])["status"])
        self.assertEqual(row["processing_status"], "processed")
        self.assertFalse(row["is_duplicate"])
        self.assertEqual(datetime.fromisoformat(row["timestamp"]).utcoffset(), timedelta())

    def test_original_website_payload(self) -> None:
        row = self.submit(WEB, fixture("website/contact"))
        self.assertEqual(row["submission"]["message_type"], "contact_form")
        self.assertEqual(row["contact"]["phone"], "+919000000001")
        self.assertEqual(row["source"], "website")

    def test_comment_metadata_and_timestamp(self) -> None:
        row = self.submit(IG, fixture("instagram/comment"))
        info = row["submission"]
        self.assertEqual(info["message_type"], "comment")
        self.assertEqual(info["metadata"]["post_id"], "demo-post-9")
        self.assertEqual(info["source_timestamp"], "2026-10-01T08:45:00Z")

    def test_lead_form_and_fact_provenance(self) -> None:
        payload = fixture("instagram/lead_form")
        del payload["sender"]["username"]
        row = self.submit(IG, payload)
        self.assertEqual(row["submission"]["provided"]["budget_inr"], 70000)
        self.assertIsNone(row["fields"]["budget_inr"])
        self.assertNotIn("Example Paper", json.dumps(row["history"]))
        replay = self.submit(IG, payload)
        self.assertEqual(replay["submission"], row["submission"])

    def test_website_structured_answers(self) -> None:
        for kind in ("service", "consultation"):
            payload = fixture(f"website/{kind}")
            row = self.submit(WEB, payload)
            self.assertEqual(row["submission"]["message_type"], payload["message_type"])
            for key in ("company", "location", "service", "timeline", "budget_inr"):
                self.assertEqual(row["submission"]["provided"][key], payload["form"].get(key))

    def test_missing_contact_enters_review(self) -> None:
        row = self.submit(WEB, fixture("incomplete/no_contact"))
        self.assertEqual(row["next_action"], "human_review")
        self.assertEqual(row["status"], "Review")
        self.assertEqual(row["messages"], [])
        self.assertTrue(all(v is None for v in row["submission"]["provided"].values()))

    def test_invalid_event_ids(self) -> None:
        for value in ("", "   ", "\u200b", 5, None, "x" * 101):
            self.submit(WEB, {"submission_id": value, "form": {"message": "Hello"}}, 422)
        self.submit(IG, {"sender": {"username": "demo"}, "text": "Hi"}, 422)

    def test_invalid_identifiers(self) -> None:
        for email in ("abc", "a..b@example.test", "a@-example.test", "@example.test"):
            self.submit(WEB, web("id", email=email), 422)
        for phone in ("1234", "+14155552671", "5000000000", "9o00000000"):
            self.submit(WEB, web("id", phone=phone), 422)
        for username in ("@bad name", "bad!", "a..b", "x" * 31):
            self.submit(IG, {"mid": "ig", "sender": {"username": username}, "text": "hi"}, 422)

    def test_invalid_messages_never_enter_transaction(self) -> None:
        self.engine.write_hook = Mock()
        for text in ("", " \t\r\n", "\u200b\u200d", "x" * 4001):
            self.submit(WEB, web("bad", text), 422)
        self.engine.write_hook.assert_not_called()
        self.submit(WEB, web("ok", "x" * 4000))

    def test_malformed_json_and_wrong_shape(self) -> None:
        for raw in (b'{"broken":', b'["private"]', b'null', b'{}', b'\xff\xfe\x03'):
            response = self.client.post(WEB, content=raw, headers={"Content-Type": "application/json"})
            self.assertEqual(response.status_code, 422)
            self.assertNotIn("private", response.text)
            self.assertFalse(response.json()["success"])

    def test_unexpected_fields_and_control_attempts(self) -> None:
        for key in ("score", "owner", "status", "decision", "is_admin"):
            self.submit(WEB, web("extra", **{key: "Hot"}), 422)
            self.submit(IG, {**fixture("instagram/comment"), key: "Hot"}, 422)
        self.assertEqual(self.engine.summary(), [])

    def test_invalid_timestamp_message_type_and_metadata(self) -> None:
        for value in ("yesterday", "2026-01-01T12:00:00", "2026-02-31T00:00:00Z", 123):
            self.submit(WEB, {**web("id"), "timestamp": value}, 422)
        self.submit(WEB, {**web("id"), "message_type": "dm"}, 422)
        self.submit(IG, {**fixture("instagram/comment"), "message_type": "purchase"}, 422)
        self.submit(WEB, {**web("id"), "metadata": {"status": "Closed"}}, 422)

    def test_normalize_email_phone_and_instagram_handle(self) -> None:
        lead = normalize(Instagram(
            mid="test", sender={"username": " @Demo_12 ", "email": " A@Example.Test ",
                                "phone": "91 90000-00001"}, text=" Hello "
        ))
        self.assertEqual(lead.identities(), {
            "email": "a@example.test", "phone": "+919000000001", "handle": "demo_12"
        })
        self.assertEqual(lead.original_text, " Hello ")
        self.assertEqual(lead.text, "Hello")
        self.assertEqual(lead.received_at.utcoffset(), timedelta())

    def test_extract_only_literal_unambiguous_contacts(self) -> None:
        lead = normalize(Website(**web("literal", "Call +91 90000 00001 or A@Example.test.")))
        self.assertEqual(lead.email, "a@example.test")
        self.assertEqual(lead.phone, "+919000000001")
        other = normalize(Website(**web("second", "a@example.test b@example.test Budget INR 9000000000")))
        self.assertEqual(other.identities(), {})

    def test_unicode_and_emoji(self) -> None:
        text = "  Cafe\u0301\u200b\r\n👩🏽‍💻  👨‍👩‍👧‍👦  "
        lead = normalize(Website(**web("unicode", text)))
        self.assertEqual(lead.text, "Café\n👩🏽‍💻  👨‍👩‍👧‍👦")
        self.assertEqual(lead.original_text, text)

    def test_multilingual_messages_reach_existing_extractor(self) -> None:
        with patch.object(self.engine.extractor, "run", wraps=self.engine.extractor.run) as run:
            for name in ("tamil", "hinglish", "hindi", "tanglish", "mixed"):
                body = fixture(f"multilingual/{name}")
                self.submit(IG if "mid" in body else WEB, body)
                original = body["text"] if "mid" in body else body["form"]["message"]
                self.assertEqual(run.call_args.args[0], original)

    def test_cross_channel_email_and_same_source_scoped_id(self) -> None:
        a = self.submit(IG, fixture("duplicates/01_instagram"))
        b = self.submit(WEB, fixture("duplicates/02_website"))
        self.assertEqual(a["lead_id"], b["lead_id"])
        self.assertEqual(a["event_id"], b["event_id"])
        self.assertEqual((b["source"], b["lead_source"]), ("website", "instagram"))
        self.assertEqual(b["duplicate"], "matched")
        self.assertFalse(b["is_duplicate"])
        self.assertEqual(b["contact"]["name"], "Demo Studio")
        self.assertEqual(b["contact"]["phone"], "+919000000005")
        captures = [h for h in b["history"] if h["step"] == "capture"]
        self.assertEqual(len(captures), 2)
        self.assertEqual(len(b["messages"]), 1)

    def test_cross_channel_phone(self) -> None:
        a = self.submit(IG, {"mid": "p", "sender": {"username": "ph", "phone": "09000000001"},
                             "text": "I need a chatbot."})
        b = self.submit(WEB, web("q", "I need a chatbot.", phone="+91 90000 00001"))
        self.assertEqual(a["id"], b["id"])
        self.assertEqual(len(b["messages"]), 1)

    def test_webhook_replay_has_stable_timestamp_and_fresh_trace(self) -> None:
        body = fixture("duplicates/replay")
        first = self.submit(WEB, body)
        second = self.submit(WEB, body)
        self.assertEqual(first["history"], second["history"])
        self.assertEqual(first["timestamp"], second["timestamp"])
        self.assertNotEqual(first["correlation_id"], second["correlation_id"])
        self.assertTrue(second["is_duplicate"])
        self.assertEqual(second["duplicate"], "replay")

    def test_conflicting_event_id_and_metadata(self) -> None:
        body = fixture("website/service")
        self.submit(WEB, body)
        self.submit(WEB, {**body, "metadata": {"form_id": "other"}}, 409)
        body["form"]["budget_inr"] += 1
        self.submit(WEB, body, 409)
        self.assertEqual(self.engine.crm.analytics()["webhook_events"], 1)

    def test_concurrent_http_retries(self) -> None:
        body = fixture("duplicates/replay")
        with ThreadPoolExecutor(5) as pool:
            rows = list(pool.map(lambda _: self.submit(WEB, body), range(8)))
        self.assertEqual(sum(row["is_duplicate"] for row in rows), 7)
        self.assertEqual(len({r["lead_id"] for r in rows}), 1)
        self.assertEqual(self.engine.crm.analytics()["messages_logged"], 1)

    def test_pre_phase_three_fingerprint(self) -> None:
        body = fixture("instagram/direct_message")
        row = self.submit(IG, body)
        normalized = normalize(Instagram(**body))
        previous = normalized.model_dump(include={
            "name", "email", "phone", "handle", "source", "key", "text"
        })
        with closing(self.engine.open()) as db, db:
            db.execute("UPDATE events SET fingerprint=?, result=json_remove(result,'$.submission')",
                       (digest(pack(previous)),))
        replay = self.submit(IG, body)
        self.assertEqual(replay["id"], row["id"])
        self.assertIsNone(replay["submission"])
        self.assertTrue(replay["is_duplicate"])

    def test_database_failure_bounded_and_sanitized(self) -> None:
        self.engine.write_hook = Mock(side_effect=sqlite3.OperationalError("private-value"))
        reply = self.submit(WEB, web("db"), 503)
        self.assertEqual(self.engine.write_hook.call_count, 2)
        raw = Path(str(self.db) + ".queue").read_text("utf8")
        self.assertNotIn("private-value", raw + pack(reply))
        self.assertEqual(json.loads(raw)["correlation_id"], reply["correlation_id"])
        self.assertEqual(self.engine.summary(), [])

    def test_transient_connection_failure_recovers(self) -> None:
        open_db = self.engine.open
        failures = [sqlite3.OperationalError("busy")]

        def open_after_failure() -> sqlite3.Connection:
            if failures:
                raise failures.pop()
            return open_db()

        with patch.object(self.engine, "open", side_effect=open_after_failure) as connect:
            self.submit(WEB, web("transient"))
            self.assertEqual(connect.call_count, 2)

    def test_unexpected_processing_failure_rolls_back_and_records_error(self) -> None:
        with patch.object(self.engine.extractor, "run", side_effect=RuntimeError("private-value")):
            reply = self.submit(WEB, web("fail"), 500)
        self.assertEqual(self.engine.summary(), [])
        errors = self.client.get("/errors").json()
        self.assertEqual(errors[0]["stage"], "ingestion")
        self.assertNotIn("private-value", pack(errors) + pack(reply))
        self.assertEqual(self.submit(WEB, web("fail"))["duplicate"], "new")

    def test_injection_and_complaints(self) -> None:
        for url, name, flag in ((IG, "injection", "injection"), (WEB, "complaint", "sensitive")):
            row = self.submit(url, fixture(f"adversarial/{name}"))
            self.assertEqual(row["status"], "Review")
            self.assertEqual(row["decision"]["flag"], flag)
            self.assertEqual(row["messages"], [])

    def test_sticky_opt_out_across_channels(self) -> None:
        email = "stop@example.test"
        self.submit(WEB, web("stop", "unsub\u200dscribe", email=email))
        row = self.submit(IG, {"mid": "later", "sender": {"username": "demo", "email": email},
                               "text": "We need a website in 10 days. Budget INR 90000."})
        self.assertTrue(row["opted_out"])
        self.assertEqual(row["messages"], [])

    def test_privacy_and_trace(self) -> None:
        buffer = StringIO()
        with redirect_stderr(buffer), TestClient(create(self.engine)) as client:
            response = client.post(WEB, json=web("private-id", "private message",
                                                  email="hidden@example.test"),
                                   headers={"Authorization": "Bearer private-key",
                                            "X-Correlation-ID": "private-key"})
            row = response.json()
            bad = client.post(WEB, json=web("private-id", email="private-invalid"))
        output = buffer.getvalue() + pack(row["history"]) + bad.text
        for marker in ("private-id", "private message", "hidden@example.test",
                       "private-key", "private-invalid"):
            self.assertNotIn(marker, output)
        self.assertIn(row["correlation_id"], buffer.getvalue())
        capture = next(e for e in row["history"] if e["step"] == "capture")
        self.assertEqual(capture["detail"]["correlation_id"], row["correlation_id"])

    def test_swagger_and_simulator(self) -> None:
        paths = self.client.get("/openapi.json").json()["paths"]
        for url in (IG, WEB):
            self.assertTrue({"200", "409", "422", "500", "503"} <= paths[url]["post"]["responses"].keys())
        with redirect_stdout(StringIO()):
            self.assertTrue(simulate(self.client, "batch"))
            initial = self.engine.crm.analytics()
            self.assertTrue(simulate(self.client, "batch"))
        self.assertEqual(self.engine.crm.analytics(), initial)
