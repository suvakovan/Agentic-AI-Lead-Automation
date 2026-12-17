"""Heuristic confidence band analysis across five intervals."""
from statistics import mean

INTERVALS = (
    ("0.00-0.50", 0.0, 0.50),
    ("0.50-0.65", 0.50, 0.65),
    ("0.65-0.80", 0.65, 0.80),
    ("0.80-0.90", 0.80, 0.90),
    ("0.90-1.00", 0.90, 1.01),
)


def compute_confidence_analysis(records: list[dict]) -> dict:
    bands = []
    high_conf_errors = []
    for label, lo, hi in INTERVALS:
        sub = [r for r in records if r.get("confidence") is not None and lo <= float(r["confidence"]) < hi]
        n = len(sub)
        correct = sum(r.get("predicted_classification") == r.get("expected_classification") for r in sub)
        handovers = sum(r.get("actual_action") == "review" for r in sub)
        bands.append({
            "interval": label,
            "count": n,
            "mean_confidence": round(mean(float(r["confidence"]) for r in sub), 3) if n else None,
            "observed_accuracy": round(correct / n, 4) if n else None,
            "incorrect_count": n - correct,
            "handover_rate": round(handovers / n, 4) if n else None,
        })
        if label == "0.90-1.00":
            for r in sub:
                if r.get("predicted_classification") != r.get("expected_classification"):
                    high_conf_errors.append(r["scenario_id"])
    return {
        "is_heuristic": True,
        "bands": bands,
        "high_confidence_incorrect_ids": high_conf_errors,
    }
