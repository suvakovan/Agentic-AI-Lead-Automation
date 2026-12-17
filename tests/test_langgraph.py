"""Phase 5 integration, persistence and crash-window tests."""
import json
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
from uuid import uuid4

import httpx
from fastapi.testclient import TestClient
from langgraph.errors import GraphRecursionError
from pydantic import SecretStr, ValidationError

from app.config import Settings
from app.engine import Conflict, Engine, Offline
from app.extract import Extractor
from app.schema import empty
from app.workflows import nodes
from app.workflows.lead_graph import compile_graph
from app.workflows.state import ReviewInput, Start, visited
from scripts.simulate_workflow import SCENARIOS, journey, website


class LangGraphTests(TestCase):
    def setUp(self):
        self.tmp = TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / "crm.db"
        self.engine = Engine(self.path, Extractor(mode="offline", settings=Settings()))
        self.secret = uuid4().hex
        self.settings = Settings(log_level="CRITICAL",
                                 workflow_reviewer_token=SecretStr(self.secret))

    def test_graph_and_boundaries(self):
        graph = compile_graph()
        self.assertIn("human_review", graph.get_graph().nodes)
        self.assertEqual(len(visited([str(i) for i in range(40)], ["x", "x"])), 32)
        with self.assertRaises(ValidationError):
            Start.model_validate({"source": "customer-controlled"})
        with self.assertRaises(ValidationError):
            ReviewInput(decision="send anything")
        diagram = Path("docs/langgraph_workflow.mmd").read_text("utf8")
        self.assertEqual(diagram, graph.get_graph().draw_mermaid())

    def test_journey_optout_while_paused(self):
        records = journey(self.engine)
        self.assertEqual(records[2]["duplicate"], "replay")
        paused = records[3]["workflow_id"]
        status = self.engine.workflows.status(paused)
        self.assertEqual((status["workflow_status"], status["selected_action"]),
                         ("completed", "opt_out"))
        with closing(self.engine.open()) as db:
            self.assertEqual(db.execute("SELECT count(*) FROM leads").fetchone()[0], 1)
            self.assertEqual(db.execute("SELECT count(*) FROM events").fetchone()[0], 4)
            self.assertEqual(db.execute("SELECT count(*) FROM outbox").fetchone()[0], 2)

    def test_routing_matrix(self):
        for key, state in (
            ("hot", "Invited"), ("warm", "Followed up"), ("cold", "Parked"),
            ("missing", "Review"), ("legal", "Review"), ("injection", "Review"),
            ("human", "Review"), ("opt_out", "Opted out"),
        ):
            with self.subTest(key=key):
                item = website(key, SCENARIOS[key])
                item.form.email = key + "@example.test"
                record = self.engine.ingest(item)
                self.assertEqual(record["status"], state)
                expected = "pending_review" if state == "Review" else "completed"
                self.assertEqual(record["workflow_status"], expected)

    def test_persistence_resume_and_duplicate_decision(self):
        record = self.engine.ingest(website("review", SCENARIOS["human"]))
        workflow = record["workflow_id"]
        restarted = Engine(self.path)
        self.assertEqual(restarted.workflows.status(workflow)["workflow_status"], "pending_review")
        decision = ReviewInput(decision="close")
        first = restarted.workflows.resume(workflow, decision)
        second = restarted.workflows.resume(workflow, decision)
        self.assertEqual(first, second)
        self.assertEqual(first["crm_status"], "Closed")
        self.assertEqual(first["workflow_status"], "completed")
        history = restarted.get(record["id"])["history"]
        self.assertEqual(sum(a["step"] == "workflow_review" for a in history), 1)
        with self.assertRaises(Conflict):
            restarted.workflows.resume(workflow, ReviewInput(decision="unsafe"))

    def test_reviewer_routes_and_validation(self):
        record = self.engine.ingest(website("review", SCENARIOS["human"]))
        route = "/api/v1/workflows/" + record["workflow_id"]
        with TestClient(create_app(self.engine, self.settings)) as client:
            for url in (route, route + "/history", "/api/v1/workflows/health"):
                self.assertEqual(client.get(url).status_code, 401)
            self.assertEqual(client.post(route + "/resume", json={"decision": "close"}).status_code, 401)
            client.headers["Authorization"] = "Bearer " + self.secret
            self.assertEqual(client.get("/api/v1/workflows/health").status_code, 200)
            self.assertEqual(client.get(route).json()["workflow_status"], "pending_review")
            history = client.get(route + "/history").json()
            self.assertTrue(any(row["result"] == "paused" for row in history))
            self.assertNotIn(self.secret, json.dumps(history))
            self.assertEqual(client.post(route + "/resume", json={"decision": "invalid"}).status_code, 422)
            self.assertEqual(client.post(route + "/resume", json={"decision": "close"}).status_code, 200)
            self.assertEqual(client.get("/api/v1/workflows/" + str(uuid4())).status_code, 404)
        with TestClient(create_app(self.engine, Settings(log_level="CRITICAL"))) as client:
            self.assertEqual(client.get(route).status_code, 503)

    def test_webhook_response_has_workflow(self):
        with TestClient(create_app(self.engine, self.settings)) as client:
            body = website("api", SCENARIOS["hot"]).model_dump(mode="json")
            response = client.post("/webhooks/website", json=body)
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.json()["workflow_status"], "completed")
            self.assertTrue(response.json()["workflow_id"])

    def test_all_review_decisions(self):
        for decision in ("approve_follow_up", "request_information", "reject", "unsafe", "close"):
            item = website(decision, SCENARIOS["human"])
            item.form.email = decision + "@example.test"
            record = self.engine.ingest(item)
            result = self.engine.workflows.resume(record["workflow_id"], ReviewInput(decision=decision))
            self.assertEqual(result["workflow_status"], "completed")
            self.assertEqual(result["crm_status"],
                             "Assigned" if decision in ("approve_follow_up", "request_information") else "Closed")
            self.assertEqual(self.engine.get(record["id"])["messages"], [])

    def test_concurrent_replay_and_changed_payload(self):
        item = website("race", SCENARIOS["hot"])
        with patch.object(self.engine.extractor, "qualify", wraps=self.engine.extractor.qualify) as call:
            with ThreadPoolExecutor(4) as pool:
                results = list(pool.map(self.engine.ingest, [item] * 4))
        self.assertEqual(call.call_count, 1)
        self.assertEqual(len({r["workflow_id"] for r in results}), 1)
        self.assertEqual(sum(r["duplicate"] == "replay" for r in results), 3)
        with self.assertRaises(Conflict):
            self.engine.ingest(website("race", "Changed"))

    def test_distinct_events_with_shared_prefix_do_not_block_consent(self):
        store = self.engine.workflows.store
        with store.ownership("ab" + "0" * 62):
            with patch("app.workflows.checkpoint.time.sleep", side_effect=AssertionError("blocked")):
                with store.ownership("ab" + "1" * 62):
                    pass

    def test_failure_after_commit_recovers_without_action_or_inference(self):
        item = website("crash", SCENARIOS["hot"])
        original = nodes.outcome
        failed = False

        def crash(state, ctx):
            nonlocal failed
            if not failed:
                failed = True
                raise RuntimeError("private crash marker")
            return original(state, ctx)

        with patch.object(nodes, "outcome", crash), self.assertRaises(RuntimeError):
            self.engine.ingest(item)
        self.assertEqual(len(self.engine.get(1)["messages"]), 1)
        restarted = Engine(self.path, self.engine.extractor)
        with patch.object(restarted.extractor, "qualify", side_effect=AssertionError("duplicate inference")):
            result = restarted.ingest(item)
        self.assertEqual(result["workflow_status"], "completed")
        self.assertEqual(len(result["messages"]), 1)
        self.assertIsNone(restarted.workflows.status(result["workflow_id"])["error_category"])
        self.assertEqual(restarted.crm.analytics()["unresolved_errors"], 0)
        recovered = next(t for t in restarted.workflows.store.history(result["workflow_id"])
                         if t["node"] == "store_invite")
        self.assertEqual((recovered["failures"], recovered["resolved"]), (1, True))

    def test_provider_failures_recover_or_pause(self):
        valid = empty().model_copy(update={
            "need": "website", "intent": "project", "budget_inr": 100000, "timeline_days": 15,
        })
        for key, plan in (
            ("repair", ["{}", valid.model_dump_json()]),
            ("schema", [json.dumps({**valid.model_dump(), "budget_inr": "100000"})] * 3),
            ("timeout", ["timeout"] * 3),
            ("auth", [401]),
        ):
            calls = []
            def provider(request):
                calls.append(1)
                value = plan[len(calls) - 1]
                if value == "timeout":
                    raise httpx.ReadTimeout("private marker")
                if isinstance(value, int):
                    return httpx.Response(value)
                return httpx.Response(200, json={"choices": [{"message": {"content": value}}]})
            self.engine.extractor = Extractor(mode="live", settings=Settings(), transport=httpx.MockTransport(provider))
            item = website(key, SCENARIOS["hot"])
            item.form.email = key + "@example.test"
            with patch("app.extract.time.sleep"):
                record = self.engine.ingest(item)
            status = self.engine.workflows.status(record["workflow_id"])
            self.assertEqual(len(calls), len(plan))
            self.assertEqual(status["inference_attempts"], len(plan))
            self.assertEqual(record["workflow_status"], "completed" if key == "repair" else "pending_review")
            self.engine.ingest(item)
            self.assertEqual(len(calls), len(plan))
            self.assertNotIn("private marker", str(self.engine.workflows.store.history(record["workflow_id"])))

    def test_crm_failure_and_resume_from_checkpoint(self):
        item = website("storage", SCENARIOS["hot"])
        def fail():
            raise sqlite3.OperationalError("private database marker")
        self.engine.write_hook = fail
        with self.assertRaises(Offline):
            self.engine.ingest(item)
        self.assertEqual(self.engine.summary(), [])
        self.assertTrue(Path(str(self.path) + ".queue").exists())
        self.engine.write_hook = lambda: None
        with patch.object(self.engine.extractor, "qualify", side_effect=AssertionError("re-extracted")):
            result = self.engine.ingest(item)
        self.assertEqual(result["status"], "Invited")

    def test_delivery_failure_pauses(self):
        def fail():
            raise OSError("synthetic")
        self.engine.send_hook = fail
        result = self.engine.ingest(website("send", SCENARIOS["hot"]))
        self.assertEqual(result["workflow_status"], "pending_review")
        self.assertEqual(result["messages"][0]["state"], "failed")
        self.assertEqual(self.engine.workflows.status(result["workflow_id"])["action_status"], "failed")

    def test_state_isolation_and_masking(self):
        records = []
        for i in range(2):
            item = website(str(i), "I am the founder of Demo Retail in Chennai. " + SCENARIOS["hot"])
            item.form.email = f"private{i}@example.test"
            records.append(self.engine.ingest(item))
        with self.engine.workflows.session() as graph:
            states = []
            for record in records:
                run = self.engine.workflows.store.lookup(record["workflow_id"])
                states.append(graph.get_state(self.engine.workflows.config(run)).values)
        self.assertNotEqual(states[0]["thread_id"], states[1]["thread_id"])
        self.assertNotEqual(states[0]["lead_id"], states[1]["lead_id"])
        for private in ("Demo Retail", "Chennai", "private0@example.test", "I am the founder"):
            self.assertNotIn(private, json.dumps(states))

    def test_recursion_limit(self):
        from app.workflows.workflow_service import WorkflowService
        original = WorkflowService.config
        with patch.object(WorkflowService, "config", lambda _, run: {
            **original(run), "recursion_limit": 1,
        }), self.assertRaises(GraphRecursionError):
            self.engine.ingest(website("limit", SCENARIOS["hot"]))
        self.assertEqual(self.engine.summary(), [])
        result = self.engine.ingest(website("limit", SCENARIOS["hot"]))
        self.assertEqual(result["workflow_status"], "completed")


    def test_restore_rechecks_latest_budget_instead_of_replaying_score_preview(self):
        self.engine.ingest(website("initial", "Need a website. Budget INR 80000."))
        item = website("reply", "Please launch it in 15 days.")
        with patch.object(self.engine, "commit_event", side_effect=Offline("outage")):
            with self.assertRaises(Offline):
                self.engine.ingest(item)
        self.engine.ingest(website("revision", "Budget INR 25000."))
        restarted = Engine(self.path, self.engine.extractor)
        with patch.object(restarted.extractor, "qualify", side_effect=AssertionError("re-extracted")):
            recovered = restarted.ingest(item)
        self.assertEqual(recovered["fields"]["budget_inr"], 25000)
        self.assertEqual(recovered["fields"]["timeline_days"], 15)
        self.assertEqual(recovered["score"], "Warm")
        self.assertEqual([m["kind"] for m in recovered["messages"]], ["follow_up"])
        status = restarted.workflows.status(recovered["workflow_id"])
        self.assertEqual(status["action_status"], "suppressed")
        self.assertEqual(status["qualification"]["budget_inr"], 25000)

    def test_corrupted_projection_routes_to_one_review(self):
        original = self.engine.extractor.qualify

        def corrupt(lead):
            result = original(lead)
            result.qualification.missing_fields = []
            result.qualification.extraction_confidence = 1.0
            return result

        with patch.object(self.engine.extractor, "qualify", side_effect=corrupt):
            record = self.engine.ingest(website("bad-projection", SCENARIOS["warm"]))
        self.assertEqual(record["workflow_status"], "pending_review")
        self.assertEqual(record["messages"], [])
        status = self.engine.workflows.status(record["workflow_id"])
        self.assertEqual(status["error_category"], "invalid_qualification")
        self.assertIn("error_review", status["completed_nodes"])
        self.assertEqual(self.engine.crm.analytics()["pending_reviews"], 1)

    def test_handover_after_meeting_preference_owns_one_interrupt(self):
        from datetime import datetime, timedelta, timezone
        hot = self.engine.ingest(website("meeting", SCENARIOS["hot"]))
        self.engine.schedule(hot["id"], datetime.now(timezone.utc) + timedelta(days=3))
        first = self.engine.ingest(website("hold", SCENARIOS["human"]))
        second = self.engine.ingest(website("again", SCENARIOS["human"]))
        self.assertEqual(first["workflow_status"], "pending_review")
        self.assertEqual(second["workflow_status"], "completed")
        self.assertEqual(self.engine.crm.analytics()["pending_reviews"], 1)
        self.assertTrue(self.engine.workflows.status(first["workflow_id"])["awaiting_decision"])

    def test_legacy_receipt_rejects_changed_first_replay_without_poisoning_id(self):
        original = website("old", SCENARIOS["hot"])
        result = self.engine.ingest(original)
        # Simulate a pre-graph CRM with a new, empty checkpoint database.
        from app.workflows.checkpoint import Checkpoints
        self.engine.workflows.store = Checkpoints(str(self.path.with_name("migration.db")))
        with self.assertRaises(Conflict):
            self.engine.ingest(website("old", "Different message"))
        replay = self.engine.ingest(original)
        self.assertEqual(replay["duplicate"], "replay")
        self.assertEqual(result["messages"], replay["messages"])

    def test_resume_after_interrupted_review_write_requires_same_decision(self):
        item = website("decision", SCENARIOS["human"])
        record = self.engine.ingest(item)
        workflow = record["workflow_id"]
        decision = ReviewInput(decision="close")
        with patch.object(self.engine, "transact", side_effect=Offline("outage")):
            with self.assertRaises(Offline):
                self.engine.workflows.resume(workflow, decision)
        restarted = Engine(self.path, self.engine.extractor)
        restarted.ingest(item)
        self.assertEqual(restarted.get(record["id"])["status"], "Review")
        with self.assertRaises(Conflict):
            restarted.workflows.resume(workflow, ReviewInput(decision="approve_follow_up"))
        status = restarted.workflows.resume(workflow, decision)
        self.assertEqual(status["crm_status"], "Closed")
        trace = restarted.workflows.store.history(workflow)
        self.assertTrue(next(t for t in trace if t["node"] == "human_review")["paused_at"])
        self.assertTrue(next(t for t in trace if t["node"] == "apply_review")["resolved"])

    def test_workflow_bearer_and_safe_error_contract(self):
        route = "/api/v1/workflows/health"
        with TestClient(create_app(self.engine, self.settings)) as client:
            for auth in (self.secret, "Basic " + self.secret, "Bearer incorrect"):
                response = client.get(route, headers={"Authorization": auth})
                self.assertEqual(response.status_code, 401)
                self.assertFalse(response.json()["success"])
                self.assertEqual(response.json()["correlation_id"], response.headers["X-Correlation-ID"])
                self.assertNotIn(self.secret, response.text)

    def test_staff_access_in_swagger_and_legacy_online_routes(self):
        with TestClient(create_app(self.engine, Settings(log_level="CRITICAL"))) as client:
            operation = client.get("/openapi.json").json()["paths"]["/api/v1/workflows/{workflow_id}/resume"]["post"]
            self.assertIn({"WorkflowReviewer": []}, operation["security"])
            self.assertEqual(client.post("/leads/1/accept").status_code, 503)
            self.assertEqual(client.post("/leads/1/resolve", json={"outcome": "Qualified"}).status_code, 503)
        with TestClient(create_app(self.engine, self.settings)) as client:
            for path in ("/leads/1/accept", "/leads/+1/accept", "/leads/1.0/resolve"):
                self.assertEqual(client.post(path).status_code, 401)

    def test_concurrent_resume_once(self):
        record = self.engine.ingest(website("race-review", SCENARIOS["human"]))
        workflow = record["workflow_id"]
        decision = ReviewInput(decision="unsafe")
        with ThreadPoolExecutor(3) as pool:
            results = list(pool.map(lambda _: self.engine.workflows.resume(workflow, decision), range(3)))
        self.assertEqual({r["crm_status"] for r in results}, {"Closed"})
        history = self.engine.get(record["id"])["history"]
        self.assertEqual(sum(e["step"] == "workflow_review" for e in history), 1)


    def test_duplicate_failures_share_one_resolvable_incident(self):
        item = website("incident", SCENARIOS["warm"])
        with patch.object(self.engine.extractor, "run", side_effect=RuntimeError("synthetic-private")):
            for _ in range(2):
                with self.assertRaises(RuntimeError):
                    self.engine.ingest(item)
        with closing(self.engine.open()) as db:
            rows = db.execute("SELECT * FROM errors WHERE stage='ingestion'").fetchall()
            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0]["attempts"], 2)
            self.assertNotIn("synthetic-private", rows[0]["reason"])
        result = self.engine.ingest(item)
        with closing(self.engine.open()) as db:
            row = db.execute("SELECT lead,resolved FROM errors WHERE stage='ingestion'").fetchone()
            self.assertEqual(tuple(row), (result["id"], 1))

    def test_provider_budget_survives_crash_before_result_checkpoint(self):
        from app.llm.base import Reply
        from unittest.mock import Mock
        provider = Mock(model="mock")
        provider.name = "nvidia"
        provider.infer.side_effect = [RuntimeError("lost dispatch"), Reply("{"), Reply("{}")]
        agent = Extractor(mode="live", settings=Settings(), provider=provider)
        item = website("dispatch", SCENARIOS["hot"])
        with self.assertRaises(RuntimeError):
            Engine(self.path, agent).ingest(item)
        with self.assertRaises(Conflict):
            self.engine.ingest(item)
        restarted = Engine(self.path, agent)
        with patch("app.extract.time.sleep"):
            result = restarted.ingest(item)
        status = restarted.workflows.status(result["workflow_id"])
        self.assertEqual(status["workflow_status"], "pending_review")
        self.assertEqual(provider.infer.call_count, 3)
        self.assertEqual(status["inference_attempts"], 3)
        self.assertEqual(status["retry_count"], 2)
        self.assertIsNone(status["tokens_in"])
        self.assertEqual(result["messages"], [])
        with closing(restarted.open()) as db:
            self.assertEqual(db.execute("SELECT attempts FROM errors WHERE stage='llm'").fetchone()[0], 3)


def create_app(engine, settings):
    from app.main import create
    return create(engine, settings=settings)
