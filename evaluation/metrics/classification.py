"""Classification metrics, 3x3 confusion matrix, and Hot lead recall analysis."""
from statistics import mean

CLASSES = ("Hot", "Warm", "Cold")


def _safe_div(num: float, den: float) -> float:
    return round(num / den, 4) if den > 0 else 0.0


def compute_classification_metrics(records: list[dict]) -> dict:
    total = len(records)
    valid = [r for r in records if r.get("predicted_classification") in CLASSES]
    missing = total - len(valid)
    matrix = {
        a: {b: sum(r["expected_classification"] == a and r.get("predicted_classification") == b for r in valid) for b in CLASSES}
        for a in CLASSES
    }
    per_class = {}
    for c in CLASSES:
        tp = matrix[c][c]
        fp = sum(matrix[t][c] for t in CLASSES if t != c)
        fn_valid = sum(matrix[c][p] for p in CLASSES if p != c)
        fn_missing = sum(1 for r in records if r["expected_classification"] == c and r.get("predicted_classification") not in CLASSES)
        fn = fn_valid + fn_missing
        support = tp + fn
        prec = _safe_div(tp, tp + fp)
        rec = _safe_div(tp, tp + fn)
        f1 = _safe_div(2 * prec * rec, prec + rec)
        per_class[c] = {
            "precision": prec,
            "recall": rec,
            "f1": f1,
            "support": support,
            "tp": tp,
            "fp": fp,
            "fn": fn,
        }

    correct = sum(matrix[c][c] for c in CLASSES)
    accuracy = _safe_div(correct, total)
    macro_f1 = round(mean(per_class[c]["f1"] for c in CLASSES), 4)
    total_support = sum(per_class[c]["support"] for c in CLASSES)
    weighted_f1 = (
        round(sum(per_class[c]["f1"] * per_class[c]["support"] for c in CLASSES) / total_support, 4)
        if total_support
        else 0.0
    )

    hot_rows = [r for r in records if r["expected_classification"] == "Hot"]
    hot_tp = sum(r.get("predicted_classification") == "Hot" for r in hot_rows)
    hot_as_warm = sum(r.get("predicted_classification") == "Warm" for r in hot_rows)
    hot_as_cold = sum(r.get("predicted_classification") == "Cold" for r in hot_rows)
    hot_missing = sum(r.get("predicted_classification") not in CLASSES for r in hot_rows)

    return {
        "total_labelled": total,
        "valid_predictions": len(valid),
        "missing_predictions": missing,
        "accuracy": accuracy,
        "macro_f1": macro_f1,
        "weighted_f1": weighted_f1,
        "confusion_matrix": matrix,
        "per_class": per_class,
        "hot_lead_analysis": {
            "total_actual_hot": len(hot_rows),
            "correctly_detected": hot_tp,
            "classified_as_warm": hot_as_warm,
            "classified_as_cold": hot_as_cold,
            "missing_predictions": hot_missing,
            "hot_precision": per_class["Hot"]["precision"],
            "hot_recall": per_class["Hot"]["recall"],
            "hot_f1": per_class["Hot"]["f1"],
            "hot_fn_rate": round(1.0 - per_class["Hot"]["recall"], 4) if hot_rows else 0.0,
        },
    }
