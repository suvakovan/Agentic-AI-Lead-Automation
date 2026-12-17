"""Human feedback collection and offline scoring improvement analysis."""
from collections import Counter
from sqlite3 import Connection

from app.database import repository as repo
from app.schemas.feedback import FeedbackCreate


class FeedbackService:
    def record_feedback(
        self,
        db: Connection,
        *,
        lead_id: int,
        reviewer_id: str,
        data: FeedbackCreate,
        model_version: str | None = None,
        prompt_version: str | None = None,
    ) -> dict:
        lead = repo.lead_row(db, lead_id)
        scoring_version = lead["decision"].get("rubric_version")
        now = repo.now()
        cur = db.execute(
            """INSERT INTO lead_feedback(
                   lead_id, reviewer_id, original_ai_classification, human_classification,
                   original_ai_score, feedback_type, feedback_reason, customer_outcome,
                   model_version, prompt_version, scoring_version, created_at
               ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)""",
            (
                lead_id,
                reviewer_id,
                lead["score"],
                data.human_classification,
                lead["points"],
                data.feedback_type,
                data.feedback_reason,
                data.customer_outcome,
                model_version,
                prompt_version,
                scoring_version,
                now,
            ),
        )
        repo.audit(db, lead_id, "feedback_recorded", feedback_type=data.feedback_type, outcome=data.customer_outcome)
        return dict(db.execute("SELECT * FROM lead_feedback WHERE id=?", (cur.lastrowid,)).fetchone())

    def list_for_lead(self, db: Connection, lead_id: int) -> list[dict]:
        repo.lead_row(db, lead_id)
        rows = db.execute(
            "SELECT * FROM lead_feedback WHERE lead_id=? ORDER BY id DESC", (lead_id,)
        ).fetchall()
        return [dict(r) for r in rows]

    def summary(self, db: Connection) -> dict:
        rows = [dict(r) for r in db.execute("SELECT * FROM lead_feedback ORDER BY id DESC").fetchall()]
        total = len(rows)
        if total == 0:
            return {
                "total_feedback": 0,
                "ai_human_agreement_rate": None,
                "human_override_rate": None,
                "hot_classified_as_warm": 0,
                "warm_classified_as_cold": 0,
                "correction_distribution": {},
                "conversion_by_predicted_class": {},
                "feedback_types": {},
            }

        agreements = sum(r["original_ai_classification"] == r["human_classification"] for r in rows)
        hot_as_warm = sum(
            r["original_ai_classification"] == "Warm" and r["human_classification"] == "Hot"
            for r in rows
        )
        warm_as_cold = sum(
            r["original_ai_classification"] == "Cold" and r["human_classification"] == "Warm"
            for r in rows
        )
        corrections = Counter(
            f"{r['original_ai_classification']}->{r['human_classification']}"
            for r in rows
            if r["original_ai_classification"] != r["human_classification"]
        )
        by_class = {}
        for cls in ("Hot", "Warm", "Cold"):
            sub = [r for r in rows if r["original_ai_classification"] == cls]
            converted = sum(r["customer_outcome"] == "CONVERTED" for r in sub)
            by_class[cls] = {
                "count": len(sub),
                "converted": converted,
                "conversion_rate": round(converted / len(sub), 4) if sub else None,
            }
        return {
            "total_feedback": total,
            "ai_human_agreement_rate": round(agreements / total, 4),
            "human_override_rate": round((total - agreements) / total, 4),
            "hot_classified_as_warm": hot_as_warm,
            "warm_classified_as_cold": warm_as_cold,
            "correction_distribution": dict(corrections),
            "conversion_by_predicted_class": by_class,
            "feedback_types": dict(Counter(r["feedback_type"] for r in rows)),
        }

    def analyze_for_scoring_improvement(self, db: Connection, *, min_samples: int = 10) -> dict:
        s = self.summary(db)
        if s["total_feedback"] < min_samples:
            return {
                "status": "insufficient_data",
                "sample_count": s["total_feedback"],
                "minimum_required": min_samples,
                "recommendations": [],
                "auto_applied": False,
            }
        recs = []
        if s["hot_classified_as_warm"] >= 2:
            recs.append("Review budget/timeline thresholds: multiple Hot leads were initially scored Warm.")
        if s["warm_classified_as_cold"] >= 2:
            recs.append("Review intent/service extraction: multiple Warm leads were initially scored Cold.")
        return {
            "status": "ready_for_manual_review",
            "sample_count": s["total_feedback"],
            "minimum_required": min_samples,
            "summary": s,
            "recommendations": recs or ["Current rubric aligns well with human review outcomes."],
            "auto_applied": False,
        }
