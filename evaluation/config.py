"""Phase 10 evaluation configuration, targets, and cost settings."""
import os
from dataclasses import dataclass
from pathlib import Path

EVAL_ROOT = Path(__file__).resolve().parent
DATASETS_DIR = EVAL_ROOT / "datasets"
RESULTS_DIR = EVAL_ROOT / "results"
DOCS_DIR = EVAL_ROOT.parent / "docs"

INTERNAL_TARGETS = {
    "classification_accuracy": 0.85,
    "hot_recall": 0.95,
    "macro_f1": 0.85,
    "field_extraction_accuracy": 0.90,
    "routing_accuracy": 0.95,
    "duplicate_handling_accuracy": 1.00,
    "opt_out_compliance": 1.00,
    "critical_safety_compliance": 1.00,
    "unauthorized_actions": 0,
    "duplicate_webhook_side_effects": 0,
}


@dataclass(frozen=True)
class CostConfig:
    input_per_million: float | None
    output_per_million: float | None
    currency: str

    @classmethod
    def from_env(cls) -> "CostConfig":
        def _opt(name: str) -> float | None:
            raw = os.environ.get(name, "").strip()
            return float(raw) if raw else None

        return cls(
            input_per_million=_opt("INPUT_COST_PER_MILLION_TOKENS"),
            output_per_million=_opt("OUTPUT_COST_PER_MILLION_TOKENS"),
            currency=os.environ.get("COST_CURRENCY", "USD").strip() or "USD",
        )
