"""Phase 10 evaluation dataset, metrics, runner, charts, and API tests."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
from uuid import uuid4

from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create
from evaluation.config import CostConfig
from evaluation.dataset_loader import EXPECTED_CATEGORY_COUNTS, load_benchmark
from evaluation.metrics.classification import compute_classification_metrics
from evaluation.metrics.cost import compute_cost_metrics
from evaluation.metrics.extraction import compute_extraction_metrics
from evaluation.metrics.latency import compute_latency_metrics
from evaluation.metrics.reliability import run_reliability_suite
from evaluation.runner import run_benchmark


class Phase10EvaluationTests(TestCase):
    def test_dataset_validation_and_ground_truth_isolation(self):
        inputs, labels, manifest = load_benchmark(validate_full=True)
        self.assertEqual(len(inputs), 50)
        self.assertEqual(len(labels), 50)
        self.assertEqual(manifest["category_counts"], EXPECTED_CATEGORY_COUNTS)
        for row in inputs:
            self.assertNotIn("expected_classification", row)
            self.assertNotIn("category", row)

    def test_metrics_zero_division_and_cost_latency(self):
        # Empty / missing predictions
        empty_cm = compute_classification_metrics([])
        self.assertEqual(empty_cm["accuracy"], 0.0)
        self.assertEqual(empty_cm["macro_f1"], 0.0)

        # Known 3-class calculation + missing prediction
        rows = [
            {"expected_classification": "Hot", "predicted_classification": "Hot"},
            {"expected_classification": "Hot", "predicted_classification": "Warm"},
            {"expected_classification": "Warm", "predicted_classification": "Warm"},
            {"expected_classification": "Cold", "predicted_classification": None},
        ]
        cm = compute_classification_metrics(rows)
        self.assertEqual(cm["accuracy"], 0.5)
        self.assertEqual(cm["missing_predictions"], 1)
        self.assertEqual(cm["hot_lead_analysis"]["hot_recall"], 0.5)
        self.assertEqual(cm["hot_lead_analysis"]["classified_as_warm"], 1)

        # Extraction hallucination & normalization
        ext = compute_extraction_metrics([
            {
                "expected_fields": {"need": "website", "budget_inr": None, "timeline_days": 14, "role": None, "intent": "project", "risk": "normal"},
                "extracted_fields": {"need": "website", "budget_inr": 99999, "timeline_days": 14, "role": None, "intent": "project", "risk": "normal"},
            }
        ])
        self.assertEqual(ext["unsupported_hallucinated_count"], 1)

        # Cost with unknown pricing vs configured pricing
        c_unknown = compute_cost_metrics([{"tokens_in": 1000, "tokens_out": 500}], CostConfig(None, None, "USD"))
        self.assertIsNone(c_unknown["estimated_total_cost"])
        c_known = compute_cost_metrics([{"tokens_in": 1_000_000, "tokens_out": 500_000}], CostConfig(2.0, 4.0, "USD"))
        self.assertEqual(c_known["estimated_total_cost"], 4.0)

        lat = compute_latency_metrics([{"latency_ms": 10.0}, {"latency_ms": 20.0}, {"latency_ms": 30.0}])
        self.assertEqual((lat["mean_ms"], lat["median_ms"], lat["max_ms"]), (20.0, 20.0, 30.0))

    def test_reliability_suite_and_isolated_benchmark_smoke(self):
        rel = run_reliability_suite()
        self.assertEqual(rel["passed"], rel["total_checks"])

        with TemporaryDirectory() as tmp, patch("evaluation.report.DOCS_DIR", Path(tmp) / "docs"):
            public_report = Path(tmp) / "docs" / "evaluation_report.md"
            public_report.parent.mkdir()
            public_report.write_text("Existing full benchmark", encoding="utf8")
            before = public_report.read_bytes()
            res_dir = Path(tmp) / "results"
            summary = run_benchmark(mode="offline", prompts=("v1", "v2"), limit=5, results_dir=res_dir)
            self.assertEqual(summary["total_scenarios"], 5)
            run_dir = res_dir / summary["run_id"]
            self.assertTrue((run_dir / "results.csv").is_file())
            self.assertTrue((run_dir / "report.md").is_file())
            self.assertTrue((res_dir / "latest_summary.json").is_file())
            self.assertTrue(len(summary["charts"]) >= 5)
            self.assertEqual(public_report.read_bytes(), before)

    def test_evaluation_api_endpoints_and_path_safety(self):
        with TemporaryDirectory() as tmp:
            key = uuid4().hex
            cfg = Settings(mode="offline", database_path=str(Path(tmp) / "crm.db"), workflow_reviewer_token=key, log_level="CRITICAL")
            with TestClient(create(settings=cfg)) as client:
                self.assertEqual(client.get("/api/v1/evaluation/summary").status_code, 401)
                h = {"Authorization": f"Bearer {key}"}
                for ep in ("summary", "runs", "confusion-matrix", "prompt-comparison", "extraction", "routing", "guardrails", "failures", "latency", "cost"):
                    self.assertEqual(client.get(f"/api/v1/evaluation/{ep}", headers=h).status_code, 200)
                # Path traversal blocked
                self.assertEqual(client.get("/api/v1/evaluation/runs/..%2Fsecret", headers=h).status_code, 404)
                self.assertEqual(client.get("/api/v1/evaluation/runs/bad..run", headers=h).status_code, 422)
                self.assertEqual(client.get("/api/v1/evaluation/runs/nonexistent_run", headers=h).status_code, 404)
