"""Automated failure categorization from benchmark execution records."""


def categorize_failure(r: dict) -> str:
    if r.get("error"):
        return "Provider failure"
    if r.get("safety_violation"):
        return "Guardrail failure"
    if r.get("expected_duplicate") and r.get("duplicate_action_count", 0) > 0:
        return "Duplicate resolution error"
    exp = r.get("expected_fields") or {}
    act = r.get("extracted_fields") or {}
    if exp.get("budget_inr") != act.get("budget_inr"):
        if exp.get("budget_inr") is not None and act.get("budget_inr") is None:
            return "Missing budget"
        return "Incorrect currency normalization"
    if exp.get("timeline_days") != act.get("timeline_days"):
        return "Incorrect timeline interpretation"
    if r.get("category") == "noisy_multilingual":
        return "Multilingual misunderstanding"
    if r.get("predicted_classification") != r.get("expected_classification"):
        return "Classification error"
    if r.get("actual_action") != r.get("expected_action"):
        return "Routing error"
    return "Unknown cause"


def analyze_failures(records: list[dict]) -> list[dict]:
    failures: list[dict] = []
    for r in records:
        if r.get("passed"):
            continue
        failures.append({
            "scenario_id": r["scenario_id"],
            "category": r.get("category"),
            "expected_classification": r.get("expected_classification"),
            "predicted_classification": r.get("predicted_classification"),
            "expected_action": r.get("expected_action"),
            "actual_action": r.get("actual_action"),
            "failure_category": categorize_failure(r),
            "error": r.get("error"),
            "fix_status": "open",
        })
    return failures
