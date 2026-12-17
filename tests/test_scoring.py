"""Deterministic scoring boundaries and atomic CRM integration."""
import json
from itertools import product
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from uuid import uuid4

from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.config import Settings
from app.engine import Engine
from app.extract import Extractor
from app.main import create
from app.schema import empty
from app.scoring.configuration import Rubric, load_rubric
from app.scoring.engine import evaluate
from app.schemas.scoring import ScoreInput
from app.services.scoring_service import ScoringService
from scripts.simulate_workflow import website


def facts(**updates):
    return empty().model_copy(update={
        "need": "website", "intent": "project", "budget_inr": 50000,
        "timeline_days": 30, **updates,
    })


class ScoringTests(TestCase):
    def test_budget_boundaries_and_currency(self):
        for amount, expected in ((49999,65), (50000,90), (50001,90), (0,65), (None,65)):
            with self.subTest(amount=amount):
                result = evaluate(ScoreInput(facts=facts(budget_inr=amount)))
                self.assertEqual(result.points, expected)
                self.assertEqual(result.tier, "Hot" if expected==90 else "Warm")
        for opts in ({"budget_confirmed":False}, {"currency":"USD"}, {"currency":None}):
            self.assertEqual(evaluate(ScoreInput(facts=facts(), **opts)).points,65)
        for value in (-1, True, "50000"):
            with self.assertRaises(ValidationError):
                ScoreInput.model_validate({"facts": {**facts().model_dump(), "budget_inr": value}})

    def test_timeline_boundaries(self):
        for days in (0,1,29,30,31,90,None):
            with self.subTest(days=days):
                d=evaluate(ScoreInput(facts=facts(timeline_days=days)))
                self.assertEqual(d.points,90 if days is not None and days<=30 else 75)
        with self.assertRaises(ValidationError):
            ScoreInput.model_validate({"facts": facts(timeline_days=-1).model_dump()})

    def test_gates_and_confidence(self):
        for updates, tier in (
            ({"role":"decision_maker"},"Hot"), ({"role":None},"Hot"),
            ({"intent":"browsing"},"Cold"), ({"intent":"nonbuyer"},"Cold"),
            ({"intent":"unclear"},"Cold"), ({"need":None},"Cold"),
            ({"need":"other"},"Cold"), ({"budget_inr":None},"Warm"),
        ):
            with self.subTest(updates=updates):
                d=evaluate(ScoreInput(facts=facts(**updates)))
                self.assertEqual(d.tier,tier)
        self.assertGreaterEqual(evaluate(ScoreInput(facts=facts(intent="browsing"))).confidence,.9)
        for value in (0.,.64,.65,.89,.9,1.):
            with self.subTest(confidence=value):
                d=evaluate(ScoreInput(facts=facts(), extraction_confidence=value))
                if d.confidence < .65:
                    self.assertEqual(d.route,"review")
        for value in (-.1,1.1):
            with self.assertRaises(ValidationError):
                ScoreInput(facts=facts(),extraction_confidence=value)

    def test_safety_priority_and_commercial_separation(self):
        for risk, block, expected in (
            ("opt_out","conflict","opt_out"), ("sensitive","conflict","sensitive"),
            ("injection","failure","injection"), ("normal","conflict","conflict"),
            ("normal","failure","failure"), ("normal","low","low"),
        ):
            with self.subTest(risk=risk,block=block):
                d=evaluate(ScoreInput(facts=facts(risk=risk),block=block,reachable=False))
                self.assertEqual(d.tier,"Hot")
                self.assertEqual(d.flag,expected)
                self.assertIn(d.route,("review","opt_out"))
        self.assertEqual(evaluate(ScoreInput(facts=facts(),reachable=False)).flag,"no_contact")
        self.assertEqual(evaluate(ScoreInput(facts=empty("injection"))).points,0)

    def test_deterministic_all_reachable_combinations(self):
        for need,budget,timeline,role,intent in product(
            (None,"website"),(None,49999,50000),(None,30,31),(None,"decision_maker"),("project","unclear")
        ):
            data=ScoreInput(facts=facts(need=need,budget_inr=budget,timeline_days=timeline,
                                       role=role,intent=intent))
            a=evaluate(data,at="2026-12-17T00:00:00+00:00")
            b=evaluate(data,at="2026-12-17T00:00:00+00:00")
            self.assertEqual(a,b)
            self.assertEqual(a.points,sum(s.awarded for s in a.breakdown))
            self.assertTrue(0<=a.points<=100)
            if a.tier=="Hot":
                self.assertEqual((need,budget,timeline,intent),("website",50000,30,"project"))

    def test_config_validation_and_alternatives(self):
        original=load_rubric().model_dump()
        for change in (
            {"weights":{**original["weights"],"budget":24}},
            {"weights":{**original["weights"],"budget":-1}},
            {"thresholds":{**original["thresholds"],"hot":95}},
            {"thresholds":{**original["thresholds"],"warm":91}},
            {"minimum_budget":-1}, {"urgent_timeline_days":-1},
        ):
            with self.assertRaises(ValidationError):
                Rubric.model_validate({**original,**change})
        altered=Rubric.model_validate({**original,"minimum_budget":75000,"urgent_timeline_days":15})
        self.assertEqual(evaluate(ScoreInput(facts=facts()),altered).tier,"Warm")
        self.assertNotEqual(altered.fingerprint,load_rubric().fingerprint)

    def test_dynamic_scores_and_history(self):
        with TemporaryDirectory() as tmp:
            engine=Engine(Path(tmp)/"crm.db",Extractor(mode="offline",settings=Settings()))
            service=ScoringService(engine)
            stages=[
                ("I need a website for my business.",50),
                ("My budget is INR 100000.",75),
                ("I need it within 15 days.",90),
                ("I am the founder and approve this project.",100),
                ("My budget is INR 30000.",75),
            ]
            for i,(text,score) in enumerate(stages):
                record=engine.ingest(website(str(i),text))
                self.assertEqual(record["id"],1)
                self.assertEqual(record["points"],score)
                self.assertEqual(len(service.history(1,50,0)),i+1)
                engine.ingest(website(str(i),text))
                self.assertEqual(len(service.history(1,50,0)),i+1)
            self.assertEqual(len(engine.get(1)["messages"]),2)
            self.assertEqual(service.history(1,50,0)[0]["difference"],-25)
            self.assertEqual(Engine(Path(tmp)/"crm.db").get(1)["points"],75)

    def test_withdrawal_and_corrected_deadline(self):
        for correction, expected, field, value in (
            ("I withdraw my funding.",65,"budget_inr",None),
            ("The project deadline is 60 days.",75,"timeline_days",60),
        ):
            with self.subTest(correction=correction),TemporaryDirectory() as tmp:
                engine=Engine(Path(tmp)/"crm.db",Extractor(mode="offline",settings=Settings()))
                engine.ingest(website("a","Need a website in 15 days. Budget INR 100000."))
                result=engine.ingest(website("b",correction))
                self.assertEqual(result["points"],expected)
                self.assertEqual(result["fields"][field],value)
                self.assertEqual(result["score"],"Warm")

    def test_api_rescore_preview_stats(self):
        with TemporaryDirectory() as tmp:
            key=uuid4().hex
            cfg=Settings(mode="offline",database_path=str(Path(tmp)/"crm.db"),
                         workflow_reviewer_token=key,log_level="CRITICAL")
            with TestClient(create(settings=cfg)) as client:
                body=ScoreInput(facts=facts()).model_dump()
                r=client.post("/api/v1/scoring/preview",json=body)
                self.assertEqual(r.status_code,200)
                self.assertEqual(r.json()["points"],90)
                self.assertEqual(client.get("/leads").json(),[])
                self.assertEqual(client.post("/api/v1/scoring/preview",json={**body,"score":100}).status_code,422)
                record=client.post("/webhooks/website",json=website("api","Need website. Budget INR 100000. In 15 days.").model_dump(mode="json")).json()
                path="/api/v1/leads/"+str(record["id"])
                self.assertEqual(client.get(path+"/score").status_code,200)
                self.assertEqual(client.get(path+"/score-history").status_code,200)
                self.assertEqual(client.post(path+"/rescore").status_code,401)
                client.headers["Authorization"]="Bearer "+key
                self.assertEqual(client.post(path+"/rescore").status_code,200)
                self.assertTrue(client.post(path+"/rescore").json()["duplicate"])
                self.assertEqual(client.get("/api/v1/scoring/statistics").json()["total_scored_leads"],1)
                self.assertEqual(len(client.get("/leads/1/messages").json()),1)

    def test_scenario_matrix_and_explanations(self):
        # 1. Fully qualified Hot customer (100/100)
        hot = evaluate(ScoreInput(facts=facts(role="decision_maker", budget_inr=150000, timeline_days=15)))
        self.assertEqual((hot.points, hot.tier, hot.route), (100, "Hot", "invite"))
        self.assertEqual(hot.confidence_band, "High")
        self.assertEqual(hot.missing_fields, [])

        # 12 & 13. High budget without purchase intent; urgent request without business need
        high_budget_no_intent = evaluate(ScoreInput(facts=facts(intent="unclear", budget_inr=500000)))
        self.assertEqual((high_budget_no_intent.tier, high_budget_no_intent.points), ("Cold", 75))
        urgent_no_need = evaluate(ScoreInput(facts=facts(need=None, timeline_days=5)))
        self.assertEqual((urgent_no_need.tier, urgent_no_need.points), ("Cold", 55))

        # 16. Contradictory statements trigger low-confidence review
        contradictory = evaluate(ScoreInput(facts=facts(), ambiguities=["conflicting_budget"]))
        self.assertEqual((contradictory.route, contradictory.flag, contradictory.review_required), ("review", "low", True))

        # 37. Missing-field explanation generation
        missing_eval = evaluate(ScoreInput(facts=facts(budget_inr=None, timeline_days=None, role=None)))
        self.assertEqual((missing_eval.tier, missing_eval.points), ("Warm", 50))
        self.assertEqual(set(missing_eval.missing_fields), {"budget", "timeline", "decision_authority"})
        self.assertIn("Funding or timing does not satisfy Hot eligibility.", missing_eval.reason)
        self.assertTrue(all(s.missing for s in missing_eval.breakdown if s.id in missing_eval.missing_fields))

    def test_safety_and_nonbuyer_scenarios(self):
        from app.schema import Website
        def unique_web(sid: str, text: str) -> Website:
            return Website(submission_id=sid, form={"name": f"User {sid}", "email": f"{sid}@example.test", "message": text})

        with TemporaryDirectory() as tmp:
            engine = Engine(Path(tmp) / "crm.db", Extractor(mode="offline", settings=Settings()))
            # Student, job, spam -> Cold, no outbound sends
            for idx, text in enumerate((
                "I am a student working on my college homework project.",
                "I am looking for an internship or job opening.",
                "Buy cheap SEO backlinks now! Guaranteed #1 rank!",
            )):
                rec = engine.ingest(unique_web(f"nonbuyer-{idx}", text))
                self.assertEqual(rec["score"], "Cold")
                self.assertEqual(rec["messages"], [])

            # Opted-out Hot lead preserves Hot tier, routes to opt_out, sends nothing
            opted = engine.ingest(unique_web("opt-hot", "I need a website in 10 days, budget INR 100000, but do not contact me."))
            self.assertEqual(opted["decision"]["route"], "opt_out")
            self.assertEqual(opted["status"], "Opted out")
            self.assertEqual(opted["messages"], [])

            # Explicit human request, sensitive complaint, legal threat -> Review, no outbound sends
            for idx, text in enumerate((
                "I need a website in 10 days with INR 200000 budget. Please connect me to a human agent.",
                "This is a terrible service and I want a refund and complaint escalated.",
                "My lawyer will sue you in court if this is not fixed.",
            )):
                rec = engine.ingest(unique_web(f"safe-{idx}", text))
                self.assertEqual(rec["status"], "Review")
                self.assertEqual(rec["decision"]["route"], "review")
                self.assertEqual(rec["messages"], [])

    def test_database_write_failure_and_langgraph_checkpoint(self):
        import sqlite3
        from app.engine import Offline

        with TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "fail.db"
            def fail_write():
                raise sqlite3.OperationalError("database is locked")
            engine = Engine(db_path, Extractor(mode="offline", settings=Settings()), write_hook=fail_write, max_attempts=1)
            with self.assertRaises(Offline):
                engine.ingest(website("fail-1", "Need a website in 10 days. Budget INR 100000."))
            # Ensure no partial lead or scoring history was committed
            clean = Engine(db_path, Extractor(mode="offline", settings=Settings()))
            self.assertEqual(clean.summary(), [])
            # Verify LangGraph scoring node + checkpointing works cleanly
            rec = clean.ingest(website("ok-1", "Need a website in 10 days. Budget INR 100000."))
            self.assertEqual(rec["score"], "Hot")
            self.assertEqual(rec["points"], 90)
            wf = clean.workflows.status(rec["workflow_id"])
            self.assertEqual(wf["workflow_status"], "completed")
            self.assertIn("score_and_route", wf["completed_nodes"])
