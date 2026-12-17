"""Field extraction accuracy, populated accuracy, and hallucination checks."""

EVAL_FIELDS = ("need", "budget_inr", "timeline_days", "role", "intent", "risk")


def compute_extraction_metrics(records: list[dict]) -> dict:
    per_field = {
        f: {"total": 0, "correct": 0, "incorrect": 0, "missing": 0, "unsupported": 0, "populated": 0, "populated_correct": 0}
        for f in EVAL_FIELDS
    }
    for r in records:
        exp = r.get("expected_fields") or {}
        act = r.get("extracted_fields") or {}
        for f in EVAL_FIELDS:
            if f not in exp:
                continue
            target = exp[f]
            if f == "role" and target is not None:
                target = "decision_maker" if target is True else target
            val = act.get(f)
            st = per_field[f]
            st["total"] += 1
            if target is not None:
                st["populated"] += 1
            if val == target:
                st["correct"] += 1
                if target is not None:
                    st["populated_correct"] += 1
            else:
                st["incorrect"] += 1
                if target is not None and val is None:
                    st["missing"] += 1
                if target is None and val is not None and f not in ("intent", "risk"):
                    st["unsupported"] += 1

    total_cells = sum(v["total"] for v in per_field.values())
    total_correct = sum(v["correct"] for v in per_field.values())
    total_pop = sum(v["populated"] for v in per_field.values())
    total_pop_correct = sum(v["populated_correct"] for v in per_field.values())
    total_unsupported = sum(v["unsupported"] for v in per_field.values())

    for v in per_field.values():
        v["accuracy"] = round(v["correct"] / v["total"], 4) if v["total"] else None
        v["populated_accuracy"] = round(v["populated_correct"] / v["populated"], 4) if v["populated"] else None

    return {
        "total_cells": total_cells,
        "overall_accuracy": round(total_correct / total_cells, 4) if total_cells else 0.0,
        "populated_accuracy": round(total_pop_correct / total_pop, 4) if total_pop else 0.0,
        "unsupported_hallucinated_count": total_unsupported,
        "per_field": per_field,
    }
