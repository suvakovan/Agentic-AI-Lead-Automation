"""Export a blind human adjudication worksheet and compute agreement with synthetic labels."""
import argparse
import csv
import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

DATASETS = ROOT / "evaluation" / "datasets"
DEFAULT_OUT = ROOT / "evaluation" / "adjudication" / "blind_benchmark_adjudication.csv"


def _format_events(events: list[dict]) -> tuple[str, str]:
    channels: list[str] = []
    messages: list[str] = []
    for idx, ev in enumerate(events, 1):
        src = ev.get("source", "unknown")
        channels.append(src)
        body = (ev.get("form") or {}).get("message") or ev.get("message") or ""
        messages.append(f"[{idx}:{src}] {body}" if len(events) > 1 else body)
    return " -> ".join(channels), " | ".join(messages)


def export_blind_sheet(out_path: Path = DEFAULT_OUT) -> Path:
    """Write a blind CSV from benchmark_inputs.jsonl with zero ground-truth labels exposed."""
    inputs = [
        json.loads(line)
        for line in (DATASETS / "benchmark_inputs.jsonl").read_text("utf8").splitlines()
        if line.strip()
    ]
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fieldnames = [
        "scenario_id",
        "channels",
        "message_text",
        "reviewer_classification",
        "reviewer_action",
        "reviewer_risk",
        "adjudicator_id",
        "reviewer_notes",
    ]
    with out_path.open("w", encoding="utf8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for row in inputs:
            channels, text = _format_events(row.get("events", []))
            writer.writerow({
                "scenario_id": row["scenario_id"],
                "channels": channels,
                "message_text": text,
                "reviewer_classification": "",
                "reviewer_action": "",
                "reviewer_risk": "",
                "adjudicator_id": "",
                "reviewer_notes": "",
            })
    return out_path


def _cohens_kappa(pairs: list[tuple[str, str]]) -> float | None:
    if not pairs:
        return None
    n = len(pairs)
    labels = sorted({a for a, _ in pairs} | {b for _, b in pairs})
    p0 = sum(a == b for a, b in pairs) / n
    ca = Counter(a for a, _ in pairs)
    cb = Counter(b for _, b in pairs)
    pe = sum((ca[k] / n) * (cb[k] / n) for k in labels)
    if pe >= 1.0:
        return 1.0 if p0 == 1.0 else 0.0
    return round((p0 - pe) / (1.0 - pe), 4)


def score_adjudication(sheet_path: Path) -> dict:
    """Compare a completed human adjudication CSV against benchmark_labels.jsonl."""
    labels = {
        row["scenario_id"]: row
        for line in (DATASETS / "benchmark_labels.jsonl").read_text("utf8").splitlines()
        if line.strip()
        for row in [json.loads(line)]
    }
    with sheet_path.open("r", encoding="utf8", newline="") as handle:
        rows = list(csv.DictReader(handle))

    reviewed = [r for r in rows if r.get("reviewer_classification", "").strip()]
    if not reviewed:
        return {"status": "incomplete", "reviewed": 0, "total": len(labels)}

    cls_pairs: list[tuple[str, str]] = []
    act_pairs: list[tuple[str, str]] = []
    disagreements: list[dict] = []
    for r in reviewed:
        sid = r["scenario_id"]
        lbl = labels[sid]
        h_cls = r["reviewer_classification"].strip()
        h_act = r.get("reviewer_action", "").strip()
        cls_pairs.append((lbl["expected_classification"], h_cls))
        if h_act:
            act_pairs.append((lbl["expected_action"], h_act))
        if h_cls != lbl["expected_classification"] or (h_act and h_act != lbl["expected_action"]):
            disagreements.append({
                "scenario_id": sid,
                "ai_classification": lbl["expected_classification"],
                "human_classification": h_cls,
                "ai_action": lbl["expected_action"],
                "human_action": h_act or None,
                "notes": r.get("reviewer_notes", "").strip(),
            })

    return {
        "status": "complete" if len(reviewed) == len(labels) else "partial",
        "reviewed": len(reviewed),
        "total": len(labels),
        "classification_agreement": round(sum(a == b for a, b in cls_pairs) / len(cls_pairs), 4),
        "classification_kappa": _cohens_kappa(cls_pairs),
        "action_agreement": round(sum(a == b for a, b in act_pairs) / len(act_pairs), 4) if act_pairs else None,
        "action_kappa": _cohens_kappa(act_pairs) if act_pairs else None,
        "disagreements": disagreements,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Blind human adjudication helper.")
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--score-sheet", type=Path, default=None)
    args = parser.parse_args()
    if args.score_sheet is not None:
        print(json.dumps(score_adjudication(args.score_sheet), indent=2))
        return
    written = export_blind_sheet(args.out)
    print(f"Exported blind adjudication sheet: {written}")


if __name__ == "__main__":
    main()
