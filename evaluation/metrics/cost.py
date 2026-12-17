"""Token usage and configurable cost projection metrics (never invents pricing)."""
from evaluation.config import CostConfig


def compute_cost_metrics(records: list[dict], cfg: CostConfig | None = None) -> dict:
    c = cfg or CostConfig.from_env()
    in_tok = sum(int(r.get("tokens_in") or 0) for r in records)
    out_tok = sum(int(r.get("tokens_out") or 0) for r in records)
    total_tok = in_tok + out_tok
    n = len(records)

    estimated_total = None
    per_lead = None
    projections = None
    note = None

    if total_tok == 0:
        note = "No live token usage recorded (offline/replay mode)."
    elif c.input_per_million is None or c.output_per_million is None:
        note = "Token pricing not configured (INPUT_COST_PER_MILLION_TOKENS / OUTPUT_COST_PER_MILLION_TOKENS unset)."
    else:
        in_cost = (in_tok / 1_000_000) * c.input_per_million
        out_cost = (out_tok / 1_000_000) * c.output_per_million
        estimated_total = round(in_cost + out_cost, 6)
        per_lead = round(estimated_total / max(1, n), 6)
        projections = {
            "1_lead": per_lead,
            "100_leads": round(per_lead * 100, 4),
            "1000_leads": round(per_lead * 1000, 4),
            "10000_leads": round(per_lead * 10000, 4),
        }

    return {
        "currency": c.currency,
        "input_tokens": in_tok,
        "output_tokens": out_tok,
        "total_tokens": total_tok,
        "avg_tokens_per_lead": round(total_tok / n, 2) if n else 0.0,
        "estimated_total_cost": estimated_total,
        "estimated_cost_per_lead": per_lead,
        "projections": projections,
        "note": note,
    }
