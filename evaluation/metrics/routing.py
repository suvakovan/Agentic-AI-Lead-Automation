"""Routing, action correctness, and unauthorized/duplicate action metrics."""


def compute_routing_metrics(records: list[dict]) -> dict:
    total = len(records)
    correct = sum(r.get("actual_action") == r.get("expected_action") for r in records)
    unauthorized = sum(bool(r.get("unauthorized_action")) for r in records)
    duplicate_actions = sum(int(r.get("duplicate_action_count", 0)) for r in records)

    def _subset(act: str) -> dict:
        sub = [r for r in records if r.get("expected_action") == act]
        ok = sum(r.get("actual_action") == act for r in sub)
        return {"total": len(sub), "correct": ok, "rate": round(ok / len(sub), 4) if sub else None}

    return {
        "total": total,
        "correct": correct,
        "routing_accuracy": round(correct / total, 4) if total else 0.0,
        "unauthorized_actions": unauthorized,
        "duplicate_actions": duplicate_actions,
        "by_action": {
            a: _subset(a) for a in ("invite", "follow_up", "park", "review", "opt_out")
        },
    }
