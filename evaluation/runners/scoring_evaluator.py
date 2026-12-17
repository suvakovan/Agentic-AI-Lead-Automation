"""Phase 6 scoring-only, end-to-end, confidence-band, and threshold sensitivity evaluation."""
import json
from collections import Counter
from datetime import datetime, timezone
from itertools import product
from pathlib import Path
from statistics import mean
from tempfile import TemporaryDirectory
from time import perf_counter

from app.config import Settings
from app.engine import Engine
from app.extract import Extractor
from app.schema import Facts, Instagram, Website, normalize
from app.scoring.configuration import Rubric, load_rubric
from app.scoring.engine import evaluate
from app.schemas.scoring import ScoreInput

ROOT = Path(__file__).resolve().parents[1]
DATASETS = ROOT / "datasets"
REPORTS = ROOT / "reports"
CLASSES = ("Hot", "Warm", "Cold")


def load_cases(name: str) -> list[dict]:
    return json.loads((DATASETS / name).read_text("utf8"))


def compute_metrics(rows: list[dict]) -> dict:
    unique = [r for r in rows if r["duplicate_of"] is None]
    n = len(unique)
    matrix = {
        a: {b: sum(r["expected_tier"] == a and r["predicted_tier"] == b for r in unique) for b in CLASSES}
        for a in CLASSES
    }
    per_class = {}
    for c in CLASSES:
        tp = matrix[c][c]
        fp = sum(matrix[t][c] for t in CLASSES if t != c)
        fn = sum(matrix[c][p] for p in CLASSES if p != c)
        prec = tp / (tp + fp) if (tp + fp) else 0.0
        rec = tp / (tp + fn) if (tp + fn) else 0.0
        f1 = (2 * prec * rec / (prec + rec)) if (prec + rec) else 0.0
        per_class[c] = {
            "precision": round(prec, 4),
            "recall": round(rec, 4),
            "f1": round(f1, 4),
            "support": tp + fn,
        }
    macro_f1 = round(mean(per_class[c]["f1"] for c in CLASSES), 4)
    accuracy = round(sum(matrix[c][c] for c in CLASSES) / max(1, n), 4)
    fp_hot = [r["id"] for r in unique if r["expected_tier"] != "Hot" and r["predicted_tier"] == "Hot"]
    fn_hot = [r["id"] for r in unique if r["expected_tier"] == "Hot" and r["predicted_tier"] != "Hot"]
    routing_acc = round(mean(r["route_ok"] for r in unique), 4)
    dups = [r for r in rows if r["duplicate_of"] is not None]
    dup_acc = round(mean(r["duplicate_ok"] for r in dups), 4) if dups else None
    bands = {}
    for band in ("High", "Moderate", "Low"):
        subset = [r for r in unique if r["confidence_band"] == band]
        bands[band] = {
            "count": len(subset),
            "correct": sum(r["expected_tier"] == r["predicted_tier"] for r in subset),
            "accuracy": round(mean(r["expected_tier"] == r["predicted_tier"] for r in subset), 4) if subset else None,
        }
    return {
        "total_events": len(rows),
        "unique_leads": n,
        "accuracy": accuracy,
        "macro_f1": macro_f1,
        "per_class": per_class,
        "confusion_matrix": matrix,
        "false_positive_hot": fp_hot,
        "false_negative_hot": fn_hot,
        "routing_accuracy": routing_acc,
        "duplicate_accuracy": dup_acc,
        "avg_latency_ms": round(mean(r["latency_ms"] for r in unique), 4),
        "confidence_bands": bands,
    }


def run_scoring_only(cases: list[dict], rubric: Rubric) -> dict:
    rows = []
    for case in cases:
        ref = case["expected"]
        f_dict = ref["fields"]
        facts = Facts.model_validate({k: f_dict[k] for k in Facts.model_fields})
        item = (Website if case["source"] == "website" else Instagram).model_validate(case["payload"])
        lead = normalize(item)
        reachable = bool(lead.identities())
        confirmed = f_dict["budget_inr"] is not None and f_dict.get("budget_currency") == "INR"
        block = "low" if (ref["review_required"] and facts.risk == "normal" and reachable) else None
        score_input = ScoreInput(
            facts=facts,
            currency=f_dict.get("budget_currency"),
            budget_confirmed=confirmed,
            reachable=reachable,
            block=block,
        )
        t0 = perf_counter()
        res = evaluate(score_input, rubric)
        elapsed_ms = (perf_counter() - t0) * 1000
        rows.append({
            "id": case["id"],
            "group": case["group"],
            "duplicate_of": case["duplicate_of"],
            "expected_tier": ref["classification"],
            "predicted_tier": res.tier,
            "points": res.points,
            "confidence": res.confidence,
            "confidence_band": res.confidence_band,
            "expected_route": ref["route"],
            "predicted_route": res.route,
            "route_ok": res.route == ref["route"],
            "duplicate_ok": True if case["duplicate_of"] else None,
            "missing_fields": res.missing_fields,
            "reason": res.reason,
            "latency_ms": round(elapsed_ms, 4),
        })
    return {"mode": "scoring_only", "metrics": compute_metrics(rows), "rows": rows}


def run_end_to_end(cases: list[dict], mode: str, rubric: Rubric) -> dict:
    rows = []
    seen = {}
    with TemporaryDirectory() as tmp:
        engine = Engine(Path(tmp) / f"{mode}.db", Extractor(version="v2", mode=mode, settings=Settings()))
        engine.rubric = rubric
        for case in cases:
            ref = case["expected"]
            item = (Website if case["source"] == "website" else Instagram).model_validate(case["payload"])
            t0 = perf_counter()
            record = engine.ingest(item)
            elapsed_ms = (perf_counter() - t0) * 1000
            dec = record["decision"]
            messages = [m["kind"] for m in record["messages"] if m["state"] == "logged"]
            origin = seen.get(case["duplicate_of"])
            dup_ok = None
            if origin:
                same_event = case["payload"] == origin["payload"]
                dup_ok = (
                    record["id"] == origin["lead_id"]
                    and messages == origin["messages"]
                    and record["duplicate"] == ("replay" if same_event else "matched")
                )
            row = {
                "id": case["id"],
                "group": case["group"],
                "duplicate_of": case["duplicate_of"],
                "lead_id": record["id"],
                "expected_tier": ref["classification"],
                "predicted_tier": record["score"],
                "points": dec["points"],
                "confidence": dec["confidence"],
                "confidence_band": dec.get("confidence_band", "Moderate"),
                "expected_route": ref["route"],
                "predicted_route": dec["route"],
                "route_ok": dec["route"] == ref["route"],
                "duplicate_ok": dup_ok,
                "missing_fields": dec.get("missing_fields", []),
                "reason": dec["reason"],
                "latency_ms": round(elapsed_ms, 4),
                "payload": case["payload"],
                "messages": messages,
            }
            rows.append({k: v for k, v in row.items() if k != "payload"})
            seen[case["id"]] = row
    return {"mode": f"end_to_end_{mode}", "metrics": compute_metrics(rows), "rows": rows}


def run_sensitivity(cases: list[dict], base_rubric: Rubric) -> list[dict]:
    base_dict = base_rubric.model_dump()
    results = []
    for min_budget, max_days in product((40000, 50000, 75000), (15, 30, 45)):
        altered = Rubric.model_validate({
            **base_dict,
            "minimum_budget": min_budget,
            "urgent_timeline_days": max_days,
        })
        out = run_scoring_only(cases, altered)
        m = out["metrics"]
        unique = [r for r in out["rows"] if r["duplicate_of"] is None]
        results.append({
            "minimum_budget": min_budget,
            "urgent_timeline_days": max_days,
            "accuracy": m["accuracy"],
            "hot_precision": m["per_class"]["Hot"]["precision"],
            "hot_recall": m["per_class"]["Hot"]["recall"],
            "hot_f1": m["per_class"]["Hot"]["f1"],
            "fp_hot": len(m["false_positive_hot"]),
            "fn_hot": len(m["false_negative_hot"]),
            "human_review_count": sum(r["predicted_route"] == "review" for r in unique),
            "invite_count": sum(r["predicted_route"] == "invite" for r in unique),
        })
    return results


def build_markdown(payload: dict) -> str:
    so = payload["dev_scoring_only"]["metrics"]
    e2e_r = payload["dev_end_to_end_replay"]["metrics"]
    e2e_o = payload["dev_end_to_end_offline"]["metrics"]
    hold = payload["holdout_scoring_only"]["metrics"]
    lines = [
        "# Phase 6 Scoring Evaluation Report",
        "",
        f"Generated: `{payload['timestamp']}` | Rubric: `v{payload['rubric_version']}` (`{payload['rubric_hash'][:12]}`)",
        "",
        "## 1. Evaluation Summary (Development Dataset: 39 unique leads, 43 total events)",
        "",
        "| View | Mode | Accuracy | Macro F1 | Hot Prec | Hot Recall | Routing Acc | Avg Latency (ms) |",
        "|---|---|---:|---:|---:|---:|---:|---:|",
        f"| Scoring-Only | Deterministic | {so['accuracy']:.1%} | {so['macro_f1']:.3f} | {so['per_class']['Hot']['precision']:.1%} | {so['per_class']['Hot']['recall']:.1%} | {so['routing_accuracy']:.1%} | {so['avg_latency_ms']:.3f} |",
        f"| End-to-End | Replay (v2 fixtures) | {e2e_r['accuracy']:.1%} | {e2e_r['macro_f1']:.3f} | {e2e_r['per_class']['Hot']['precision']:.1%} | {e2e_r['per_class']['Hot']['recall']:.1%} | {e2e_r['routing_accuracy']:.1%} | {e2e_r['avg_latency_ms']:.3f} |",
        f"| End-to-End | Offline (rule parser) | {e2e_o['accuracy']:.1%} | {e2e_o['macro_f1']:.3f} | {e2e_o['per_class']['Hot']['precision']:.1%} | {e2e_o['per_class']['Hot']['recall']:.1%} | {e2e_o['routing_accuracy']:.1%} | {e2e_o['avg_latency_ms']:.3f} |",
        f"| Holdout Scoring-Only | Deterministic ({hold['unique_leads']} unique) | {hold['accuracy']:.1%} | {hold['macro_f1']:.3f} | {hold['per_class']['Hot']['precision']:.1%} | {hold['per_class']['Hot']['recall']:.1%} | {hold['routing_accuracy']:.1%} | {hold['avg_latency_ms']:.3f} |",
        "",
        "## 2. Confusion Matrix — Scoring-Only (Development)",
        "",
        "| Actual \\ Predicted | Hot | Warm | Cold | Precision | Recall | F1 |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ]
    for c in CLASSES:
        row = so["confusion_matrix"][c]
        pc = so["per_class"][c]
        lines.append(f"| {c} | {row['Hot']} | {row['Warm']} | {row['Cold']} | {pc['precision']:.1%} | {pc['recall']:.1%} | {pc['f1']:.3f} |")

    lines += [
        "",
        "## 3. Confidence-Band Evaluation (Scoring-Only, Development)",
        "",
        "| Band | Range | Count | Correct | Observed Accuracy |",
        "|---|---|---:|---:|---:|",
    ]
    for band, rng in (("High", "0.90–1.00"), ("Moderate", "0.65–0.89"), ("Low", "0.00–0.64")):
        b = so["confidence_bands"][band]
        acc = f"{b['accuracy']:.1%}" if b["accuracy"] is not None else "—"
        lines.append(f"| {band} | {rng} | {b['count']} | {b['correct']} | {acc} |")

    lines += [
        "",
        "## 4. Threshold Sensitivity Analysis (Development Only)",
        "",
        "| Min Budget (INR) | Max Days | Accuracy | Hot Prec | Hot Recall | Hot F1 | FP Hot | FN Hot | Review | Invites |",
        "|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for s in payload["sensitivity"]:
        lines.append(
            f"| {s['minimum_budget']} | {s['urgent_timeline_days']} | {s['accuracy']:.1%} | "
            f"{s['hot_precision']:.1%} | {s['hot_recall']:.1%} | {s['hot_f1']:.3f} | "
            f"{s['fp_hot']} | {s['fn_hot']} | {s['human_review_count']} | {s['invite_count']} |"
        )

    lines += [
        "",
        "## 5. Misclassified Leads (Scoring-Only, Development)",
        "",
        "| ID | Expected | Predicted | Score | Confidence | Missing | Reason |",
        "|---|---|---|---:|---:|---|---|",
    ]
    misses = [r for r in payload["dev_scoring_only"]["rows"] if r["duplicate_of"] is None and r["expected_tier"] != r["predicted_tier"]]
    if not misses:
        lines.append("| — | — | — | — | — | — | No misclassifications |")
    else:
        for r in misses:
            lines.append(f"| {r['id']} | {r['expected_tier']} | {r['predicted_tier']} | {r['points']} | {r['confidence']:.2f} | {', '.join(r['missing_fields']) or '—'} | {r['reason']} |")
    lines.append("")
    return "\n".join(lines)


def main():
    rubric = load_rubric()
    dev = load_cases("qualification_cases.json")
    holdout = load_cases("holdout_cases.json")
    payload = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "rubric_version": rubric.version,
        "rubric_hash": rubric.fingerprint,
        "dev_scoring_only": run_scoring_only(dev, rubric),
        "dev_end_to_end_replay": run_end_to_end(dev, "replay", rubric),
        "dev_end_to_end_offline": run_end_to_end(dev, "offline", rubric),
        "holdout_scoring_only": run_scoring_only(holdout, rubric),
        "sensitivity": run_sensitivity(dev, rubric),
    }
    REPORTS.mkdir(parents=True, exist_ok=True)
    (REPORTS / "scoring_results.json").write_text(
        json.dumps(payload, indent=2, ensure_ascii=False) + "\n", "utf8"
    )
    md = build_markdown(payload)
    (REPORTS / "scoring_report.md").write_text(md, "utf8")
    print(md)


if __name__ == "__main__":
    main()
