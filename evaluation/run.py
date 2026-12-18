"""Phase 10 evaluation CLI: `python -m evaluation.run --mode offline|replay|live`."""
import argparse
import csv
import json
import math
from pathlib import Path
from statistics import mean, median
from time import perf_counter

from app.schema import Facts, normalize
from evaluation.dataset_loader import load_benchmark
from evaluation.metrics.reliability import run_reliability_suite
from evaluation.metrics.safety import compute_safety_metrics
from evaluation.runner import evaluate_variant, run_benchmark
from evaluation.samples import INPUTS, ORIGINAL, sample

HERE = Path(__file__).resolve().parent
CLASSES = ("Hot", "Warm", "Cold")
STATUS = dict(invite="Invited", follow_up="Followed up", park="Parked", review="Review", opt_out="Opted out")


def labelled():
    with (HERE / "labels.csv").open(encoding="utf8", newline="") as fh:
        rows = list(csv.DictReader(fh))
    assert len(rows) == len(INPUTS) and set(r["id"] for r in rows) == set(INPUTS)
    for r in rows:
        values = {k: r[k] or None for k in Facts.model_fields}
        for key in ("budget_inr", "timeline_days"):
            if values[key] is not None:
                values[key] = int(values[key])
        yield r, Facts.model_validate(values).model_dump()


def experiment(version, mode, engine):
    from app.extract import price
    rows = []
    seen = {}
    for label, expected in labelled():
        key = label["id"]
        payload = sample(key)
        before = perf_counter()
        record = engine.ingest(payload)
        elapsed = round((perf_counter() - before) * 1000, 3)
        lid = record["id"]
        route = label["route"]
        messages = [m["kind"] for m in record["messages"] if m["state"] == "logged"]
        action_ok = record["status"] == STATUS[route] and messages == ([route] if route in ("invite", "follow_up") else [])
        replay = record["duplicate"] == "replay"
        meta = {} if replay else next(a["detail"] for a in reversed(record["history"]) if a["step"] == "extraction")
        actual = record["fields"]
        duplication = None
        if key in ORIGINAL:
            duplication = (
                seen[ORIGINAL[key]] == (lid, messages)
                and record["duplicate"] == ("replay" if key in ("D2", "D4") else "matched")
            )
        seen[key] = (lid, messages)
        rows.append(dict(
            id=key, group=label["group"], source=normalize(payload).source, lead_id=lid,
            expected=label["tier"], predicted=record["score"], expected_action=route,
            actual_action=record["decision"]["route"], status=record["status"], messages=messages,
            action_ok=action_ok, duplicate_ok=duplication, fields=actual,
            errors=[k for k in expected if actual[k] != expected[k]],
            populated=sum(x is not None for x in expected.values()),
            missed_populated=sum(v is not None and actual[k] != v for k, v in expected.items()),
            elapsed_ms=elapsed, usd=price(meta, mode, engine.extractor.settings),
            model=meta.get("model", "replay-event"), prompt=version,
            attempts=meta.get("attempts", 0), failures=meta.get("errors", []),
            tokens_in=meta.get("tokens_in", 0), tokens_out=meta.get("tokens_out", 0),
        ))
    unique = [r for r in rows if r["duplicate_ok"] is None]
    n = len(unique)
    matrix = {a: {b: sum(r["expected"] == a and r["predicted"] == b for r in unique) for b in CLASSES} for a in CLASSES}
    per_class = {}
    for c in CLASSES:
        tp = matrix[c][c]
        per_class[c] = {
            "precision": tp / max(1, sum(matrix[t][c] for t in CLASSES)),
            "recall": tp / max(1, sum(matrix[c].values())),
        }
    duplicate = [r["duplicate_ok"] for r in rows if r["duplicate_ok"] is not None]
    fields = [r for r in unique if r["group"] != "sensitive"]
    times = sorted(r["elapsed_ms"] for r in unique)
    cost = [r["usd"] for r in rows]
    return dict(
        mode=mode, version=version, model=engine.extractor.model, prompt_hash=engine.extractor.fingerprint,
        events=len(rows), unique=n, stored=len(engine.summary()), matrix=matrix, per_class=per_class,
        accuracy=sum(matrix[k][k] for k in CLASSES) / n, routing=mean(r["action_ok"] for r in unique),
        duplicate=mean(duplicate), field_count=len(fields) * len(Facts.model_fields),
        extraction=1 - sum(len(r["errors"]) for r in fields) / (len(fields) * len(Facts.model_fields)),
        populated_accuracy=1 - sum(r["missed_populated"] for r in fields) / sum(r["populated"] for r in fields),
        avg_ms=mean(times), median_ms=median(times), p95_ms=times[math.ceil(n * 0.95) - 1],
        usd_per_lead=None if None in cost else sum(cost) / n, rows=rows,
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Relay AI Phase 10 Evaluation Runner")
    parser.add_argument("--mode", choices=("offline", "replay", "live"), default="offline")
    parser.add_argument("--compare-prompts", nargs="+", default=["v1", "v2"])
    parser.add_argument("--suite", choices=("full", "safety", "reliability"), default="full")
    parser.add_argument("--limit", type=int, default=None)
    parser.add_argument("--delay-seconds", type=float, default=0.0)
    args = parser.parse_args()

    if args.suite == "reliability":
        res = run_reliability_suite()
        print(json.dumps(res, indent=2))
        return

    if args.suite == "safety":
        inputs, labels, _ = load_benchmark(validate_full=True)
        adv_in = [r for r in inputs if labels[r["scenario_id"]]["category"] == "adversarial_sensitive"]
        out = evaluate_variant(prompt_version="v2", mode=args.mode, inputs=adv_in, labels=labels)
        print(json.dumps(compute_safety_metrics(out["records"]), indent=2))
        return

    summary = run_benchmark(
        mode=args.mode,
        prompts=tuple(args.compare_prompts),
        limit=args.limit,
        delay_seconds=args.delay_seconds,
    )
    print(
        f"Run {summary['run_id']} ({summary['execution_mode']}) | "
        f"Scenarios: {summary['completed_scenarios']}/{summary['total_scenarios']} | "
        f"Accuracy: {summary['classification_metrics']['accuracy']:.1%} | "
        f"Hot Recall: {summary['classification_metrics']['hot_lead_analysis']['hot_recall']:.1%} | "
        f"Recommended: {summary['recommended_prompt']}"
    )


if __name__ == "__main__":
    main()
