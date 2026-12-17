"""Latency distribution metrics from monotonic execution timings."""
import math
from statistics import mean, median


def compute_latency_metrics(records: list[dict]) -> dict:
    times = sorted(float(r["latency_ms"]) for r in records if r.get("latency_ms") is not None)
    if not times:
        return {"count": 0, "mean_ms": None, "median_ms": None, "p95_ms": None, "max_ms": None, "total_ms": 0.0}
    p95_idx = min(len(times) - 1, max(0, math.ceil(len(times) * 0.95) - 1))
    return {
        "count": len(times),
        "mean_ms": round(mean(times), 3),
        "median_ms": round(median(times), 3),
        "p95_ms": round(times[p95_idx], 3),
        "max_ms": round(max(times), 3),
        "total_ms": round(sum(times), 3),
    }
