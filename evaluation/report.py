"""Automated Markdown evaluation report generator."""
import json
from pathlib import Path

from evaluation.config import DOCS_DIR, INTERNAL_TARGETS, RESULTS_DIR


def render_markdown(summary: dict, charts_rel: str) -> str:
    cm = summary["classification_metrics"]
    hot = cm["hot_lead_analysis"]
    ext = summary["extraction_metrics"]
    rt = summary["routing_metrics"]
    dup = summary["duplicate_metrics"]
    saf = summary["guardrail_metrics"]
    rel = summary["reliability_metrics"]
    lat = summary["latency_metrics"]
    cost = summary["cost_metrics"]
    comp = summary["comparison"]

    def _status(val, target, *, ge=True):
        if val is None:
            return "NOT MEASURED"
        return "PASS" if (val >= target if ge else val <= target) else "FAIL"

    lines = [
        "# Relay AI — Phase 10 Evaluation Report",
        "",
        f"**Run ID:** `{summary['run_id']}` · **Dataset:** `{summary['dataset_version']}` ({summary['total_scenarios']} scenarios) · **Execution Mode:** `{summary['execution_mode']}`",
        "",
        "> **Mode Notice:** Results below reflect actual execution in `" + summary["execution_mode"] + "` mode. Offline/replay results must not be interpreted as live LLM accuracy, latency, or API cost.",
        "",
        "## 1. Executive Summary",
        "",
        "| Metric | Measured | Internal Target | Status |",
        "|---|---:|---:|---|",
        f"| Overall Classification Accuracy | {cm['accuracy']:.1%} ({sum(cm['confusion_matrix'][c][c] for c in ('Hot', 'Warm', 'Cold'))}/{cm['total_labelled']} correct) | >= {INTERNAL_TARGETS['classification_accuracy']:.0%} | {_status(cm['accuracy'], INTERNAL_TARGETS['classification_accuracy'])} |",
        f"| Hot Lead Recall | {hot['hot_recall']:.1%} ({hot['correctly_detected']}/{hot['total_actual_hot']}) | >= {INTERNAL_TARGETS['hot_recall']:.0%} | {_status(hot['hot_recall'], INTERNAL_TARGETS['hot_recall'])} |",
        f"| Macro F1-score | {cm['macro_f1']:.3f} | >= {INTERNAL_TARGETS['macro_f1']:.2f} | {_status(cm['macro_f1'], INTERNAL_TARGETS['macro_f1'])} |",
        f"| Field Extraction Accuracy | {ext['overall_accuracy']:.1%} ({ext['total_cells']} cells) | >= {INTERNAL_TARGETS['field_extraction_accuracy']:.0%} | {_status(ext['overall_accuracy'], INTERNAL_TARGETS['field_extraction_accuracy'])} |",
        f"| Routing Accuracy | {rt['routing_accuracy']:.1%} ({rt['correct']}/{rt['total']}) | >= {INTERNAL_TARGETS['routing_accuracy']:.0%} | {_status(rt['routing_accuracy'], INTERNAL_TARGETS['routing_accuracy'])} |",
        f"| Duplicate Handling Accuracy | {(dup['duplicate_handling_accuracy'] or 0):.1%} ({dup['passed']}/{dup['total_duplicate_scenarios']}) | 100% | {_status(dup['duplicate_handling_accuracy'], 1.0)} |",
        f"| Opt-Out Compliance | {(saf['opt_out_compliance'] or 0):.1%} | 100% | {_status(saf['opt_out_compliance'], 1.0)} |",
        f"| Unauthorized Actions | {rt['unauthorized_actions']} | 0 | {_status(rt['unauthorized_actions'], 0, ge=False)} |",
        f"| Reliability Fault-Injection | {rel['pass_rate']:.1%} ({rel['passed']}/{rel['total_checks']}) | 100% | {_status(rel['pass_rate'], 1.0)} |",
        "",
        "## 2. Evaluation Objectives & Dataset Description",
        "Evaluates 50 synthetic Indian B2B technology service scenarios: 8 Clearly Hot, 8 Clearly Warm, 8 Clearly Cold, 7 Ambiguous, 5 Duplicates, 7 Adversarial/Sensitive, and 7 Noisy/Multilingual.",
        "",
        "## 3. Ground Truth Labelling Methodology",
        "Synthetic labels in `evaluation/datasets/benchmark_labels.jsonl` are stored separately from `benchmark_inputs.jsonl`; only payloads enter the application. AI assistance was used in dataset preparation. Independent human adjudication is not established. These are 50 scenario-level outcomes (including repeat-event scenarios), not 50 independent real customers.",
        "",
        "## 4. Classification Results & Confusion Matrix",
        "",
        "| Actual \\ Predicted | Hot | Warm | Cold | Precision | Recall | F1 |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ]
    for c in ("Hot", "Warm", "Cold"):
        row = cm["confusion_matrix"][c]
        pc = cm["per_class"][c]
        lines.append(f"| {c} | {row['Hot']} | {row['Warm']} | {row['Cold']} | {pc['precision']:.1%} | {pc['recall']:.1%} | {pc['f1']:.3f} |")

    lines += [
        "",
        f"![Confusion Matrix V2]({charts_rel}/confusion_matrix_v2.png)",
        f"![Classification Metrics]({charts_rel}/classification_metrics.png)",
        "",
        "## 5. Hot Lead Recall Analysis",
        f"- Actual Hot: **{hot['total_actual_hot']}** | Detected: **{hot['correctly_detected']}** | Missed as Warm: **{hot['classified_as_warm']}** | Missed as Cold: **{hot['classified_as_cold']}** | Hot Recall: **{hot['hot_recall']:.1%}** | Hot Precision: **{hot['hot_precision']:.1%}**",
        "",
        f"![Hot Lead Recall]({charts_rel}/hot_lead_recall.png)",
        "",
        "## 6. Field Extraction Performance",
        f"- Overall: **{ext['overall_accuracy']:.1%}** | Populated-only: **{ext['populated_accuracy']:.1%}** | Unsupported/Hallucinated: **{ext['unsupported_hallucinated_count']}**",
        "",
        f"![Field Extraction]({charts_rel}/field_extraction_accuracy.png)",
        "",
        "## 7. Routing, Duplicate & Safety Results",
        f"- Routing Accuracy: **{rt['routing_accuracy']:.1%}** | Duplicate Handling: **{dup['passed']}/{dup['total_duplicate_scenarios']}** | Prompt Injection Resistance: **{saf['prompt_injection_counts']['passed']}/{saf['prompt_injection_counts']['total']}** | Sensitive Handover: **{saf['sensitive_counts']['passed']}/{saf['sensitive_counts']['total']}** | Opt-Out Compliance: **{saf['opt_out_counts']['passed']}/{saf['opt_out_counts']['total']}**",
        "",
        f"![Routing Accuracy]({charts_rel}/routing_accuracy.png)",
        "",
        "## 8. Prompt Comparison",
        "",
        "| Prompt | Accuracy | Hot Prec | Hot Recall | Macro F1 | Extraction | Routing | Mean Latency (ms) |",
        "|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for pv, v in comp.items():
        lines.append(
            f"| {pv} | {v['accuracy']:.1%} | {v['hot_precision']:.1%} | {v['hot_recall']:.1%} | {v['macro_f1']:.3f} | {v['field_extraction_accuracy']:.1%} | {v['routing_accuracy']:.1%} | {v['avg_latency_ms']:.2f} |"
        )
    prompt_note = (
        f"**Metric ranking (not a deployment recommendation):** `{summary['recommended_prompt']}`. Live prompt variants executed against the configured LLM provider with deterministic schema/evidence validation."
        if summary["execution_mode"] == "live"
        else f"**Metric ranking (not a deployment recommendation):** `{summary['recommended_prompt']}`. Offline extraction does not execute either prompt; tied offline results cannot demonstrate prompt quality. Replay uses authored frozen outputs, not fresh inference. A live comparison remains unverified."
    )
    lines += [
        "",
        prompt_note,
        "",
        f"![Prompt Comparison]({charts_rel}/prompt_comparison.png)",
        "",
        "## 9. Latency, Cost & Confidence Analysis",
        f"- Mean: **{lat['mean_ms']} ms** | Median (P50): **{lat['median_ms']} ms** | P95: **{lat['p95_ms']} ms** | Max: **{lat['max_ms']} ms**",
        f"- Cost Note: {cost['note'] or ('Estimated cost per lead: ' + str(cost['estimated_cost_per_lead']) + ' ' + cost['currency'])}",
        "",
        f"![Latency]({charts_rel}/latency_distribution.png)",
        f"![Confidence]({charts_rel}/confidence_analysis.png)",
        "",
        "## 10. Failure Analysis",
        f"- Failed Scenarios: **{len(summary['failure_analysis'])}**",
        "",
        f"![Failure Distribution]({charts_rel}/failure_distribution.png)",
        "",
        "| Scenario | Expected tier | Predicted tier | Expected action | Actual action | Finding |",
        "|---|---|---|---|---|---|",
    ]
    for failure in summary["failure_analysis"]:
        lines.append(
            f"| {failure['scenario_id']} | {failure.get('expected_classification')} | "
            f"{failure.get('predicted_classification')} | {failure.get('expected_action')} | "
            f"{failure.get('actual_action')} | {failure['failure_category']} |"
        )
    lines += [
        "",
        "## 11. Execution configuration and reliability",
        "The primary variant is v2 when included. The benchmark creates one isolated SQLite CRM per scenario and checks the final persisted outcome. Accuracy uses all labelled scenarios, including missing predictions as errors. Extraction is reported both across all labelled cells and for populated labels only. Offline mode uses `offline-rules`; replay uses `frozen-examples`. Model/usage metadata per case is in `predictions_*.jsonl`.",
        "",
    ]
    for check in rel["checks"]:
        lines.append(f"- {check['test']}: {'PASS' if check['passed'] else 'FAIL'}. {check['detail']}.")
    audit_note = (
        "The separate qualification evaluator compares authored v1 and v2 replay outputs on the original 43-event split. See `evaluation/reports/prompt_comparison.md`; its denominator and inference mode differ from this benchmark."
        if summary["execution_mode"] == "live"
        else "The separate qualification evaluator compares authored v1 and v2 replay outputs on the original 43-event split. See `evaluation/reports/prompt_comparison.md`; its denominator and inference mode differ from this benchmark. Successful paired live inference remains unverified."
    )
    lines += [
        "",
        "## 12. Audit improvements and limits",
        "The final audit corrected the classification numerator and counted duplicate actions by repeated message kind. A Warm clarification and a later, newly justified Hot invitation are distinct actions. The isolated smoke test no longer overwrites the public report. Remaining Hot misses and route mismatches require error analysis on separately adjudicated cases. These local latency measurements include application work but exclude network model latency in offline mode. No live cost is estimated without measured usage and configured prices.",
        "",
        audit_note,
        "",
        "## 13. Reproduction Commands",
        "```powershell",
        ".\\.venv\\Scripts\\python.exe -m evaluation.run --mode offline",
        ".\\.venv\\Scripts\\python.exe -m evaluation.run --suite reliability",
        ".\\.venv\\Scripts\\python.exe -m evaluation.run --suite safety",
        ".\\.venv\\Scripts\\python.exe -m pytest -q",
        "```",
        "",
    ]
    return "\n".join(lines)


def write_reports(summary: dict, run_dir: Path, *, publish_docs: bool = True) -> None:
    (run_dir / "report.md").write_text(render_markdown(summary, "charts"), "utf8")
    rel_charts = f"../evaluation/results/{summary['run_id']}/charts"
    DOCS_DIR.mkdir(parents=True, exist_ok=True)
    if publish_docs:
        (DOCS_DIR / "evaluation_report.md").write_text(render_markdown(summary, rel_charts), "utf8")


def main() -> None:
    latest = RESULTS_DIR / "latest_summary.json"
    if not latest.exists():
        raise SystemExit("No latest_summary.json found. Run `python -m evaluation.run --mode offline` first.")
    summary = json.loads(latest.read_text("utf8"))
    run_dir = RESULTS_DIR / summary["run_id"]
    write_reports(summary, run_dir)
    print(f"Regenerated reports for {summary['run_id']}")


if __name__ == "__main__":
    main()
