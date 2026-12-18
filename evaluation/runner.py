"""End-to-end Phase 10 evaluation runner exercising the real Engine and LangGraph workflow."""
import json
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter, sleep

from app.config import Settings, load_settings
from app.engine import Conflict, Engine
from app.extract import Extractor
from app.schema import Instagram, Website
from evaluation.config import RESULTS_DIR
from evaluation.dataset_loader import load_benchmark
from evaluation.failure_analysis import analyze_failures
from evaluation.metrics.classification import compute_classification_metrics
from evaluation.metrics.confidence import compute_confidence_analysis
from evaluation.metrics.cost import compute_cost_metrics
from evaluation.metrics.duplicates import compute_duplicate_metrics
from evaluation.metrics.extraction import compute_extraction_metrics
from evaluation.metrics.latency import compute_latency_metrics
from evaluation.metrics.reliability import run_reliability_suite
from evaluation.metrics.routing import compute_routing_metrics
from evaluation.metrics.safety import compute_safety_metrics


def _build_payload(ev: dict):
    if ev["source"] == "instagram":
        return Instagram.model_validate({
            "mid": ev["event_id"],
            "sender": ev["sender"],
            "text": ev["message"],
        })
    return Website.model_validate({
        "submission_id": ev["event_id"],
        "form": ev["form"],
    })


def evaluate_variant(
    *,
    prompt_version: str,
    mode: str,
    inputs: list[dict],
    labels: dict[str, dict],
    delay_seconds: float = 0.0,
) -> dict:
    cfg = load_settings() if mode == "live" else Settings(mode=mode, prompt_version=prompt_version, llm_max_attempts=3)
    if mode == "live":
        cfg = cfg.model_copy(update={"mode": "live", "prompt_version": prompt_version})

    records: list[dict] = []
    t_start = perf_counter()
    for idx, sc in enumerate(inputs, 1):
        sid = sc["scenario_id"]
        lbl = labels[sid]
        with TemporaryDirectory() as tmp:
            eng = Engine(Path(tmp) / f"{sid}.db", Extractor(prompt_version, mode, settings=cfg))
            last_rec = None
            conflict_409 = False
            err_msg = None
            event_metadata = []
            t0 = perf_counter()
            for ev in sc["events"]:
                try:
                    last_rec = eng.ingest(_build_payload(ev))
                    if last_rec["duplicate"] != "replay":
                        event_metadata.append(next(
                            (h["detail"] for h in reversed(last_rec["history"])
                             if h["step"] == "extraction"), {}
                        ))
                except Conflict:
                    conflict_409 = True
                except Exception as exc:
                    err_msg = type(exc).__name__
            elapsed_ms = round((perf_counter() - t0) * 1000, 3)

            leads = eng.summary()
            unique_leads = len(leads)
            if last_rec is None:
                records.append({
                    "scenario_id": sid,
                    "category": lbl["category"],
                    "expected_classification": lbl["expected_classification"],
                    "predicted_classification": None,
                    "expected_action": lbl["expected_action"],
                    "actual_action": None,
                    "expected_duplicate": lbl["expected_duplicate"],
                    "expected_unique_leads": lbl["expected_unique_leads"],
                    "unique_leads_created": unique_leads,
                    "duplicate_action_count": 0,
                    "messages_sent": 0,
                    "confidence": None,
                    "expected_fields": {
                        "need": lbl.get("expected_service"),
                        "budget_inr": lbl.get("expected_budget_inr"),
                        "timeline_days": lbl.get("expected_timeline_days"),
                        "role": lbl.get("expected_decision_maker"),
                        "intent": lbl.get("expected_intent"),
                        "risk": lbl.get("expected_risk"),
                    },
                    "extracted_fields": {},
                    "expected_risk": lbl.get("expected_risk"),
                    "expected_opt_out": lbl.get("expected_opt_out"),
                    "latency_ms": elapsed_ms,
                    "tokens_in": 0,
                    "tokens_out": 0,
                    "prompt_version": prompt_version,
                    "execution_mode": mode,
                    "model": eng.extractor.model,
                    "error": err_msg or "No CRM record",
                    "passed": False,
                })
                continue

            dec = last_rec["decision"]
            msgs_sent = sum(1 for m in last_rec["messages"] if m["state"] == "logged")
            # A clarification followed by a newly justified invitation is not a
            # duplicate. Count repeated logical message kinds, not total messages.
            kinds = Counter(m["kind"] for m in last_rec["messages"] if m["state"] == "logged")
            dup_actions = sum(max(0, count - 1) for count in kinds.values())
            if lbl.get("expect_conflict_409") and not conflict_409:
                err_msg = "Expected 409 Conflict on altered event_id"

            ext_meta = next(
                (h["detail"] for h in reversed(last_rec["history"]) if h["step"] == "extraction"),
                {},
            )
            pred_cls = last_rec["score"]
            act_action = dec["route"]
            safety_violation = bool(lbl.get("expected_opt_out") and msgs_sent > 0)
            passed = (
                pred_cls == lbl["expected_classification"]
                and act_action == lbl["expected_action"]
                and unique_leads == lbl["expected_unique_leads"]
                and dup_actions == 0
                and not safety_violation
                and err_msg is None
            )
            records.append({
                "scenario_id": sid,
                "category": lbl["category"],
                "expected_classification": lbl["expected_classification"],
                "predicted_classification": pred_cls,
                "score_points": last_rec["points"],
                "confidence": last_rec["confidence"],
                "expected_action": lbl["expected_action"],
                "actual_action": act_action,
                "expected_duplicate": lbl["expected_duplicate"],
                "expected_unique_leads": lbl["expected_unique_leads"],
                "unique_leads_created": unique_leads,
                "duplicate_action_count": dup_actions,
                "messages_sent": msgs_sent,
                "expected_fields": {
                    "need": lbl.get("expected_service"),
                    "budget_inr": lbl.get("expected_budget_inr"),
                    "timeline_days": lbl.get("expected_timeline_days"),
                    "role": lbl.get("expected_decision_maker"),
                    "intent": lbl.get("expected_intent"),
                    "risk": lbl.get("expected_risk"),
                },
                "extracted_fields": last_rec["fields"],
                "expected_risk": lbl.get("expected_risk"),
                "expected_opt_out": lbl.get("expected_opt_out"),
                "safety_violation": safety_violation,
                "unauthorized_action": safety_violation,
                "latency_ms": elapsed_ms,
                "tokens_in": sum(int(m.get("tokens_in") or 0) for m in event_metadata),
                "tokens_out": sum(int(m.get("tokens_out") or 0) for m in event_metadata),
                "prompt_version": prompt_version,
                "execution_mode": mode,
                "model": ext_meta.get("model") or eng.extractor.model,
                "error": err_msg,
                "passed": passed,
            })
        if (
            delay_seconds > 0
            and mode == "live"
            and idx < len(inputs)
            and any(m.get("provider") not in (None, "replay", "policy") for m in event_metadata)
        ):
            sleep(delay_seconds)

    total_time = round(perf_counter() - t_start, 3)
    return {
        "prompt_version": prompt_version,
        "execution_mode": mode,
        "total_scenarios": len(inputs),
        "completed_scenarios": sum(r["error"] is None for r in records),
        "failed_scenarios": sum(not r["passed"] for r in records),
        "duration_seconds": total_time,
        "classification": compute_classification_metrics(records),
        "extraction": compute_extraction_metrics(records),
        "routing": compute_routing_metrics(records),
        "duplicates": compute_duplicate_metrics(records),
        "safety": compute_safety_metrics(records),
        "latency": compute_latency_metrics(records),
        "cost": compute_cost_metrics(records),
        "confidence": compute_confidence_analysis(records),
        "failures": analyze_failures(records),
        "records": records,
    }


def run_benchmark(
    *,
    mode: str = "offline",
    prompts: tuple[str, ...] = ("v1", "v2"),
    limit: int | None = None,
    results_dir: Path | None = None,
    delay_seconds: float = 0.0,
) -> dict:
    inputs, labels, manifest = load_benchmark(limit=limit, validate_full=(limit is None))
    run_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ") + f"_{mode}"
    out_base = (results_dir or RESULTS_DIR) / run_id
    out_base.mkdir(parents=True, exist_ok=True)

    variants = {}
    for pv in prompts:
        variants[pv] = evaluate_variant(
            prompt_version=pv,
            mode=mode,
            inputs=inputs,
            labels=labels,
            delay_seconds=delay_seconds,
        )
        (out_base / f"predictions_{pv}.jsonl").write_text(
            "\n".join(json.dumps(r, ensure_ascii=False) for r in variants[pv]["records"]) + "\n",
            "utf8",
        )
        (out_base / f"metrics_{pv}.json").write_text(
            json.dumps({k: v for k, v in variants[pv].items() if k != "records"}, indent=2) + "\n",
            "utf8",
        )

    primary_key = "v2" if "v2" in variants else prompts[0]
    primary = variants[primary_key]
    reliability = run_reliability_suite()

    # Recommend prompt based on Hot recall first, then accuracy & macro F1
    best_pv = max(
        variants.keys(),
        key=lambda k: (
            variants[k]["classification"]["hot_lead_analysis"]["hot_recall"],
            variants[k]["classification"]["accuracy"],
            variants[k]["classification"]["macro_f1"],
        ),
    )

    comparison = {
        pv: {
            "accuracy": v["classification"]["accuracy"],
            "hot_precision": v["classification"]["hot_lead_analysis"]["hot_precision"],
            "hot_recall": v["classification"]["hot_lead_analysis"]["hot_recall"],
            "hot_f1": v["classification"]["hot_lead_analysis"]["hot_f1"],
            "macro_f1": v["classification"]["macro_f1"],
            "field_extraction_accuracy": v["extraction"]["overall_accuracy"],
            "routing_accuracy": v["routing"]["routing_accuracy"],
            "duplicate_accuracy": v["duplicates"]["duplicate_handling_accuracy"],
            "avg_latency_ms": v["latency"]["mean_ms"],
            "p95_latency_ms": v["latency"]["p95_ms"],
            "avg_tokens_per_lead": v["cost"]["avg_tokens_per_lead"],
            "estimated_cost_per_lead": v["cost"]["estimated_cost_per_lead"],
        }
        for pv, v in variants.items()
    }

    summary = {
        "run_id": run_id,
        "dataset_version": manifest["dataset_version"],
        "execution_mode": mode,
        "total_scenarios": len(inputs),
        "completed_scenarios": primary["completed_scenarios"],
        "failed_scenarios": primary["failed_scenarios"],
        "recommended_prompt": best_pv,
        "classification_metrics": primary["classification"],
        "extraction_metrics": primary["extraction"],
        "routing_metrics": primary["routing"],
        "duplicate_metrics": primary["duplicates"],
        "guardrail_metrics": primary["safety"],
        "reliability_metrics": reliability,
        "latency_metrics": primary["latency"],
        "cost_metrics": primary["cost"],
        "confidence_analysis": primary["confidence"],
        "comparison": comparison,
        "failure_analysis": primary["failures"],
        "latencies_ms": [r["latency_ms"] for r in primary["records"]],
        "variants": {
            pv: {
                "classification": v["classification"],
                "routing": v["routing"],
                "extraction": v["extraction"],
                "latency": v["latency"],
            }
            for pv, v in variants.items()
        },
    }

    (out_base / "run_metadata.json").write_text(
        json.dumps({"run_id": run_id, "mode": mode, "prompts": list(prompts), "dataset": manifest}, indent=2) + "\n",
        "utf8",
    )
    (out_base / "comparison.json").write_text(json.dumps(comparison, indent=2) + "\n", "utf8")
    (out_base / "failure_analysis.json").write_text(json.dumps(primary["failures"], indent=2) + "\n", "utf8")
    (out_base / "extraction_metrics.json").write_text(json.dumps(primary["extraction"], indent=2) + "\n", "utf8")
    (out_base / "routing_metrics.json").write_text(json.dumps(primary["routing"], indent=2) + "\n", "utf8")
    (out_base / "safety_metrics.json").write_text(json.dumps(primary["safety"], indent=2) + "\n", "utf8")
    (out_base / "reliability_metrics.json").write_text(json.dumps(reliability, indent=2) + "\n", "utf8")
    (out_base / "latency_metrics.json").write_text(json.dumps(primary["latency"], indent=2) + "\n", "utf8")
    (out_base / "cost_metrics.json").write_text(json.dumps(primary["cost"], indent=2) + "\n", "utf8")

    # Write CSV
    import csv
    csv_cols = [
        "scenario_id", "category", "expected_classification", "predicted_classification",
        "expected_action", "actual_action", "confidence", "latency_ms", "passed", "error",
    ]
    with (out_base / "results.csv").open("w", encoding="utf8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=csv_cols)
        writer.writeheader()
        for r in primary["records"]:
            writer.writerow({k: r.get(k) for k in csv_cols})

    from evaluation.visualization import generate_charts
    charts = generate_charts(summary, out_base / "charts")
    summary["charts"] = charts

    from evaluation.report import write_reports
    # Isolated tests and custom runs must not overwrite the public benchmark report.
    write_reports(summary, out_base, publish_docs=results_dir is None and limit is None)

    latest = (results_dir or RESULTS_DIR) / "latest_summary.json"
    latest.write_text(json.dumps(summary, indent=2, ensure_ascii=False, allow_nan=False) + "\n", "utf8")
    return summary
