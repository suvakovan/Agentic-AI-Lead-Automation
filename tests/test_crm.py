"""Phase 2 integration checks using only isolated, synthetic data."""

import json
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import datetime, timedelta, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from fastapi.testclient import TestClient

from app.config import ROOT, Settings
from app.database.connection import VERSION, initialize, read_transaction
from app.database.repository import move, pack
from app.database.seed import seed
from app.engine import Conflict, Engine, Offline
from app.extract import digest
from app.main import create
from app.schema import Instagram, Website, normalize

HOT = "We need a website in 8 days. Budget INR 85000."
WARM = "I need a website."
MAIL = "buyer@example.test"


def web(key: str, text: str = HOT, mail: str | None = MAIL, **extra: str) -> Website:
    return Website(submission_id=key, form=dict(message=text, email=mail, **extra))


def ig(key: str, username: str = "demo_buyer", email: str | None = MAIL) -> Instagram:
    return Instagram(mid=key, sender=dict(username=username, email=email), text=HOT)


class CRMTests(TestCase):
    def setUp(self) -> None:
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "test.db"
        self.engine = Engine(self.path)
        self.app = create(self.engine, settings=Settings(log_level="CRITICAL"))

    def test_initialization_and_version_guard(self) -> None:
        initialize(self.path)
        with closing(self.engine.open()) as db:
            self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0], VERSION)
            self.assertEqual(db.execute("PRAGMA journal_mode").fetchone()[0], "wal")
            self.assertEqual(db.execute("PRAGMA foreign_keys").fetchone()[0], 1)
            self.assertEqual(db.execute("PRAGMA foreign_key_check").fetchall(), [])
            self.assertEqual(db.execute("PRAGMA quick_check").fetchone()[0], "ok")
            with self.assertRaises(sqlite3.IntegrityError):
                db.execute("INSERT INTO aliases VALUES('email','orphan@example.test',99)")
            db.rollback()
            db.execute("PRAGMA user_version=999")
        with self.assertRaises(RuntimeError):
            initialize(self.path)

    def test_populated_legacy_migration(self) -> None:
        legacy = self.path.with_name("legacy.db")
        item = web("old", "Please contact a human.")
        result = self.engine.ingest(item)
        key = digest("website:old")
        with closing(sqlite3.connect(legacy)) as db, db:
            db.executescript((ROOT / "app/database.sql").read_text("utf8"))
            db.execute(
                """INSERT INTO leads(id,source,contact,fields,score,reason,confidence,
                   decision,status,owner,created,updated)
                   VALUES(1,'website',?,?,?,?,?,?,?,?,?,?)""",
                (pack(result["contact"]), pack(result["fields"]), result["score"],
                 result["reason"], result["confidence"], pack(result["decision"]),
                 result["status"], result["owner"], result["created"], result["updated"]),
            )
            db.execute("INSERT INTO aliases VALUES('email',?,1)", (MAIL,))
            db.execute("INSERT INTO events VALUES(?,?,1,?)",
                       (key, digest(pack(normalize(item).model_dump())), result["created"]))
            db.execute("INSERT INTO audit VALUES(1,1,?,'capture',?)",
                       (result["created"], pack({"source": "website", "event": key[:12]})))
            db.execute("INSERT INTO outbox VALUES(1,1,'invite','Synthetic','logged',1,?)",
                       (result["created"],))
            db.execute("INSERT INTO errors VALUES(1,1,'delivery',2,'TimeoutError',?,0)",
                       (result["created"],))
        migrated = Engine(legacy)
        initialize(legacy)
        current = migrated.get(1)
        self.assertEqual(current["contact"], result["contact"])
        self.assertEqual(current["history"][0]["step"], "capture")
        self.assertEqual(current["messages"][0]["idempotency_key"], "lead:1:invite")
        self.assertEqual(migrated.ingest(item)["duplicate"], "replay")
        self.assertEqual(migrated.crm.analytics()["pending_reviews"], 1)
        self.assertEqual(migrated.crm.analytics()["unresolved_errors"], 1)
        self.assertEqual(migrated.take(1)["status"], "Assigned")

    def test_migration_rollback(self) -> None:
        legacy = self.path.with_name("invalid.db")
        with closing(sqlite3.connect(legacy)) as db, db:
            db.executescript((ROOT / "app/database.sql").read_text("utf8"))
            db.execute("INSERT INTO aliases VALUES('email','orphan@example.test',99)")
        with self.assertRaises(sqlite3.IntegrityError):
            initialize(legacy)
        with read_transaction(legacy) as db:
            self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0], 0)
            self.assertEqual(len(db.execute("PRAGMA table_info(events)").fetchall()), 4)
            self.assertEqual(db.execute("SELECT count(*) FROM aliases").fetchone()[0], 1)

    def test_create_update_persist_and_audit(self) -> None:
        first = self.engine.ingest(web("1", WARM, name="Demo Buyer"))
        self.assertEqual(first["score"], "Warm")
        self.engine.ingest(web("2", "Budget INR 85000 in 12 days"))
        saved = Engine(self.path).get(first["id"])
        self.assertEqual((saved["score"], saved["points"]), ("Hot", 90))
        self.assertEqual(saved["fields"]["budget_inr"], 85000)
        self.assertEqual(saved["contact"]["name"], "Demo Buyer")
        steps = {row["step"] for row in saved["history"]}
        self.assertTrue({"created", "capture", "status", "score", "action", "decision"} <= steps)
        ai = next(h["detail"] for h in saved["history"] if h["step"] == "extraction")
        self.assertTrue({"provider", "model", "prompt", "sanitized_input", "output",
                         "tokens_in", "tokens_out", "latency_ms", "estimated_cost_usd",
                         "confidence", "final_decision"} <= ai.keys())
        self.assertNotIn(MAIL, pack(saved["history"]))
        self.assertNotIn(WARM, pack(saved["history"]))
        self.engine.ingest(web("3", "Hi"))
        self.assertEqual(self.engine.get(1)["fields"]["budget_inr"], 85000)

    def test_email_and_cross_channel_sources(self) -> None:
        first = self.engine.ingest(ig("a"))
        second = self.engine.ingest(web("b", mail=" BUYER@EXAMPLE.TEST "))
        self.assertEqual(first["id"], second["id"])
        sources = [h["detail"]["source"] for h in second["history"] if h["step"] == "capture"]
        self.assertEqual(sources, ["instagram", "website"])
        self.assertEqual(len(second["messages"]), 1)
        self.assertEqual(second["source"], "instagram")
        self.assertEqual(self.engine.crm.analytics()["webhook_events"], 2)

    def test_phone_handle_and_name_only(self) -> None:
        a = self.engine.ingest(web("1", mail=None, phone="+91 90000-00001", name="Same"))
        b = self.engine.ingest(web("2", mail=None, phone="9000000001"))
        self.assertEqual(a["id"], b["id"])
        other = self.engine.ingest(web("3", mail=None, name="Same"))
        self.assertNotEqual(a["id"], other["id"])
        c = self.engine.ingest(ig("4", "@Some_User", None))
        d = self.engine.ingest(ig("5", "some_user", None))
        self.assertEqual(c["id"], d["id"])
        self.assertEqual(len(self.engine.summary()), 3)

    def test_identity_conflict_never_creates_or_merges_profiles(self) -> None:
        self.engine.ingest(web("a", WARM))
        self.engine.ingest(web("b", WARM, "second@example.test", phone="9000000002"))
        dispute = self.engine.ingest(web("c", phone="9000000002"))
        self.assertEqual(dispute["duplicate"], "conflict")
        self.assertEqual(self.engine.crm.analytics()["pending_reviews"], 2)
        self.assertNotIn("phone", self.engine.get(1)["contact"])
        self.assertEqual(self.engine.get(2)["contact"]["email"], "second@example.test")
        self.assertEqual(len(self.engine.summary()), 2)
        self.assertEqual(self.engine.crm.analytics()["messages_logged"], 2)

    def test_concurrent_replay_and_original_result(self) -> None:
        item = web("original", WARM)
        with ThreadPoolExecutor(4) as pool:
            rows = list(pool.map(self.engine.ingest, [item] * 6))
        new = [r for r in rows if r["duplicate"] == "new"]
        self.assertEqual(len(new), 1)
        self.engine.ingest(web("update", HOT))
        replay = Engine(self.path).ingest(item)
        self.assertEqual(replay, dict(new[0], duplicate="replay"))
        self.assertEqual(self.engine.get(1)["score"], "Hot")
        with self.assertRaises(Conflict):
            self.engine.ingest(web("original", "Different payload"))
        self.assertEqual(self.engine.crm.analytics()["webhook_events"], 2)

    def test_invalid_transition_and_sticky_opt_out(self) -> None:
        self.engine.ingest(ig("a"))
        self.engine.ingest(web("b", "Stop messaging me"))
        with closing(self.engine.open()) as db, db:
            with self.assertRaises(Conflict):
                move(db, 1, "Invited")
            with self.assertRaises(sqlite3.IntegrityError):
                db.execute("INSERT INTO outbox(lead,kind) VALUES(1,'follow_up')")
        result = self.engine.ingest(ig("c", email=None))
        self.assertTrue(result["opted_out"])
        self.assertEqual(len(result["messages"]), 1)
        self.assertIn("opt_out", [h["step"] for h in result["history"]])

    def test_transaction_rolls_back_partial_event(self) -> None:
        with patch.object(self.engine.extractor, "run", side_effect=RuntimeError):
            with self.assertRaises(RuntimeError):
                self.engine.ingest(web("a"))
        self.assertEqual(self.engine.crm.analytics()["total_leads"], 0)
        with read_transaction(self.path) as db:
            for table in ("events", "aliases", "audit", "outbox", "reviews"):
                self.assertEqual(db.execute(f"SELECT count(*) FROM {table}").fetchone()[0], 0)
        self.assertEqual(self.engine.ingest(web("a"))["duplicate"], "new")

    def test_meeting_request_and_message_keys(self) -> None:
        self.engine.ingest(web("a"))
        when = datetime.now(timezone.utc) + timedelta(days=2)
        first = self.engine.schedule(1, when)
        second = self.engine.schedule(1, when.astimezone(timezone(timedelta(hours=5))))
        self.assertEqual(first, second)
        self.assertEqual(len({m["idempotency_key"] for m in first["messages"]}), 2)
        self.assertTrue(all(m["delivered_at"] for m in first["messages"]))
        self.assertEqual(sum(h["step"] == "booking" for h in first["history"]), 1)

    def test_outage_fallback_does_not_recreate_missing_database(self) -> None:
        self.engine.max_attempts = 1
        self.path.rename(self.path.with_name("detached.db"))
        with self.assertRaises(Offline):
            self.engine.ingest(web("a"))
        self.assertFalse(self.path.exists())
        raw = Path(str(self.path) + ".queue").read_text("utf8")
        self.assertEqual(json.loads(raw)["attempts"], 1)
        self.assertNotIn(MAIL, raw)

    def test_delivery_error_review_and_resolution(self) -> None:
        def fail() -> None:
            raise TimeoutError("synthetic-private-value")

        self.engine.max_attempts = 2
        self.engine.send_hook = fail
        self.engine.ingest(web("a"))
        with TestClient(self.app) as client:
            error = client.get("/errors?resolved=false&stage=delivery").json()[0]
            self.assertEqual(error["retries"], 1)
            self.assertEqual(error["reason"], "TimeoutError")
            self.assertNotIn("synthetic-private-value", pack(error))
            self.assertEqual(client.get("/reviews?status=open").json()[0]["reason"], "delivery")
            assigned = client.post("/leads/1/accept", json={"reviewer": "Sales-2"})
            self.assertEqual(assigned.json()["owner"], "Sales-2")
            closed = client.post("/leads/1/resolve", json={
                "outcome": "Qualified", "feedback": "Verified via buyer@example.test"
            })
            self.assertEqual(closed.json()["status"], "Closed")
            review = client.get("/reviews?status=resolved").json()[0]
            self.assertEqual(review["decision"], "Qualified")
            self.assertEqual(review["feedback"], "Verified via [email]")
            self.assertTrue(review["resolved_at"])
            self.assertTrue(client.get("/errors?resolved=true").json()[0]["resolved_at"])
        self.assertEqual(Engine(self.path).crm.analytics()["unresolved_errors"], 0)

    def test_seed_and_api_projections(self) -> None:
        first = seed(self.path)
        self.assertEqual(first, seed(self.path))
        self.assertEqual(first["total_leads"], 18)
        self.assertEqual(first["webhook_events"], 20)
        with TestClient(self.app) as client:
            self.assertEqual(client.get("/analytics/summary").json(), first)
            hot = client.get("/leads?classification=Hot&page_size=2")
            self.assertEqual(int(hot.headers["X-Total-Count"]), first["by_score"]["Hot"])
            self.assertEqual(len(hot.json()), 2)
            self.assertNotIn("contact", hot.text)
            self.assertNotIn("@example", hot.text)
            self.assertNotEqual(hot.json(), client.get("/leads?score=Hot&limit=2&offset=2").json())
            match = client.get("/leads?source=website&search=SEED-01&status=Invited")
            self.assertEqual([r["source"] for r in match.json()], ["instagram"])
            self.assertEqual(len(client.get("/leads?review_status=open").json()), 3)
            self.assertEqual(client.get("/leads/1").json()["id"], 1)
            self.assertEqual(len(client.get("/leads/1/history?limit=2").json()), 2)
            self.assertEqual(len(client.get("/leads/1/messages").json()), 1)
            self.assertEqual(client.get("/leads/999/history").status_code, 404)
            self.assertEqual(client.get("/leads/999/messages").status_code, 404)
            for query in ("page=0", "limit=201", "score=invalid", "source=other"):
                self.assertEqual(client.get("/leads?" + query).status_code, 422)
            self.assertEqual(client.get("/leads", params={"search": "' OR 1=1 --"}).json(), [])

    def test_remote_requests_are_rejected(self) -> None:
        with TestClient(self.app, client=("192.0.2.1", 12345)) as client:
            self.assertEqual(client.get("/leads", headers={"host": "localhost"}).status_code, 403)
