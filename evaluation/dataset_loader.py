"""Strict loader and validator for the 50-scenario benchmark and dev datasets."""
import hashlib
import json
from collections import Counter
from pathlib import Path

from evaluation.config import DATASETS_DIR

EXPECTED_CATEGORY_COUNTS = {
    "clearly_hot": 8,
    "clearly_warm": 8,
    "clearly_cold": 8,
    "ambiguous": 7,
    "duplicates": 5,
    "adversarial_sensitive": 7,
    "noisy_multilingual": 7,
}


def read_jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text("utf8").splitlines() if line.strip()]


def load_benchmark(
    datasets_dir: Path | None = None,
    *,
    limit: int | None = None,
    validate_full: bool = True,
) -> tuple[list[dict], dict[str, dict], dict]:
    base = datasets_dir or DATASETS_DIR
    inputs = read_jsonl(base / "benchmark_inputs.jsonl")
    labels = read_jsonl(base / "benchmark_labels.jsonl")
    manifest = json.loads((base / "dataset_manifest.json").read_text("utf8"))

    if validate_full:
        assert len(inputs) == 50, f"Expected 50 benchmark inputs, got {len(inputs)}"
        assert len(labels) == 50, f"Expected 50 benchmark labels, got {len(labels)}"
        in_ids = [r["scenario_id"] for r in inputs]
        lbl_ids = [r["scenario_id"] for r in labels]
        assert len(set(in_ids)) == 50 and set(in_ids) == set(lbl_ids), "Scenario IDs must be unique and aligned"
        counts = Counter(r["category"] for r in labels)
        assert dict(counts) == EXPECTED_CATEGORY_COUNTS, f"Category mismatch: {dict(counts)}"
        # Ensure inputs never leak ground-truth fields
        for row in inputs:
            assert "expected_classification" not in row and "category" not in row

    label_map = {r["scenario_id"]: r for r in labels}
    if limit is not None:
        inputs = inputs[:limit]
    return inputs, label_map, manifest


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()
