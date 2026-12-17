"""Configurable bounded retry policy with exponential backoff, jitter, and non-retryable codes."""
import json
import random
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from app.config import ROOT

DEFAULT_RELIABILITY_PATH = ROOT / "config" / "reliability_policy.json"
NON_RETRYABLE_CODES = frozenset({
    "missing_credentials",
    "authentication_failed",
    "unsupported_request",
    "invalid_payload",
    "opt_out",
})


def load_reliability_policy(path: Path | None = None) -> dict[str, Any]:
    target = path or DEFAULT_RELIABILITY_PATH
    return json.loads(target.read_text("utf8"))


@dataclass(frozen=True)
class RetryPolicy:
    max_attempts: int = 3
    base_delay_seconds: float = 0.25
    max_delay_seconds: float = 4.0
    jitter_ratio: float = 0.2
    timeout_seconds: float = 30.0

    @classmethod
    def from_config(cls, path: Path | None = None) -> "RetryPolicy":
        cfg = load_reliability_policy(path)["retry"]
        return cls(**cfg)

    def should_retry(self, error_code: str, attempt: int) -> bool:
        if attempt >= self.max_attempts:
            return False
        return error_code not in NON_RETRYABLE_CODES

    def compute_delay(self, attempt: int, *, retry_after: float = 0.0) -> float:
        exp = min(self.max_delay_seconds, self.base_delay_seconds * (2 ** max(0, attempt - 1)))
        jitter = random.uniform(0, exp * self.jitter_ratio)
        return max(retry_after, round(exp + jitter, 3))
