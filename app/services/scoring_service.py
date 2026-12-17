"""Read projections and authorized action-free rescoring."""
import json
from collections import Counter, defaultdict

from app.database import repository as repo
from app.database.connection import read_transaction
from app.extract import digest
from app.schema import Facts
from app.scoring.engine import evaluate
from app.scoring.history import rows, save
from app.schemas.scoring import ScoreInput


class ScoringService:
    def __init__(self, engine):
        self.engine = engine

    def score(self, lead: int) -> dict:
        with read_transaction(self.engine.path) as db:
            decision = repo.lead_row(db, lead)["decision"]
            return {"lead_id": lead, "result": decision,
                    "versioned": "rubric_version" in decision}

    def history(self, lead: int, limit: int, offset: int) -> list[dict]:
        with read_transaction(self.engine.path) as db:
            return rows(db, lead, limit, offset)

    def rescore(self, lead: int) -> dict:
        def apply(db):
            current = repo.lead_row(db, lead)
            old = current["decision"]
            block = old.get("flag")
            if block not in ("conflict", "failure", "low", "no_contact", "limit", "delivery"):
                block = None
            if current["status"] in ("Review", "Assigned", "Closed", "Time requested"):
                block = block or "low"
            facts = Facts.model_validate(current["fields"])
            if current["opted_out"]:
                facts.risk = "opt_out"
            data = ScoreInput(
                facts=facts, reachable=bool({k:v for k,v in current["contact"].items()
                                            if k in ("email", "phone", "handle") and v}),
                budget_confirmed=old.get("budget_confirmed", False),
                currency=old.get("currency"), extraction_confidence=old.get("extraction_confidence"),
                ambiguities=old.get("ambiguities", []), block=block,
            )
            key = "rescore:" + digest(data.model_dump_json() + self.engine.rubric.fingerprint)
            previous = db.execute("SELECT result FROM scoring_history WHERE lead=? AND event=?",
                                  (lead, key)).fetchone()
            if previous:
                return {"lead_id": lead, "result": json.loads(previous[0]), "duplicate": True}
            decision = evaluate(data, self.engine.rubric).model_dump()
            repo.record(db, lead, facts, decision)
            db.execute("UPDATE leads SET owner=? WHERE id=?", (current["owner"], lead))
            save(db, lead, key, None, current)
            return {"lead_id": lead, "result": decision, "duplicate": False}
        return self.engine.transact("rescore:" + str(lead), apply)

    def statistics(self) -> dict:
        with read_transaction(self.engine.path) as db:
            leads = [dict(row) for row in db.execute("SELECT id,source,score,decision,status FROM leads")]
            decisions = [json.loads(row["decision"]) for row in leads]
            classes = Counter(row["score"] for row in leads)
            missing = Counter(field for d in decisions for field in d.get("missing_fields", []))
            sources = defaultdict(Counter)
            for row in leads:
                sources[row["source"]][row["score"]] += 1
            changes = [dict(row) for row in db.execute(
                """SELECT substr(at,1,10) AS day, count(*) AS decisions,
                   sum(json_extract(result,'$.points')-previous_points) AS net_points
                   FROM scoring_history GROUP BY substr(at,1,10) ORDER BY day"""
            )]
            total = len(leads)
            return {
                "total_scored_leads": total, "classification_distribution": dict(classes),
                "average_score": sum(d.get("points", 0) for d in decisions)/total if total else None,
                "average_confidence": sum(d.get("confidence", 0) for d in decisions)/total if total else None,
                "low_confidence_count": sum(d.get("confidence", 0) < .65 for d in decisions),
                "human_review_count": sum(r["status"] in ("Review", "Assigned") for r in leads),
                "missing_fields": dict(missing), "source_distribution": dict(sources),
                "score_changes_by_day": changes,
                "unversioned_leads": sum("rubric_version" not in d for d in decisions),
            }
