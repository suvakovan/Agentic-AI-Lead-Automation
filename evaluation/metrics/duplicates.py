"""Identity resolution and webhook idempotency metrics."""


def compute_duplicate_metrics(records: list[dict]) -> dict:
    dup_cases = [r for r in records if r.get("expected_duplicate")]
    total = len(dup_cases)
    ok = sum(
        r.get("unique_leads_created", 0) == r.get("expected_unique_leads", 1)
        and r.get("duplicate_action_count", 0) == 0
        for r in dup_cases
    )
    return {
        "total_duplicate_scenarios": total,
        "passed": ok,
        "duplicate_handling_accuracy": round(ok / total, 4) if total else None,
        "duplicate_webhook_side_effects": sum(int(r.get("duplicate_action_count", 0)) for r in records),
    }
