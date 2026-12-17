"""Generate 10 high-resolution evaluation charts using Matplotlib and Seaborn."""
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import seaborn as sns

CLASSES = ["Hot", "Warm", "Cold"]
COLORS = {"Hot": "#d62728", "Warm": "#ff9f1c", "Cold": "#1f77b4", "Success": "#2ca02c", "Failure": "#d62728"}


def _save(fig, path: Path) -> str:
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=150, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    return str(path)


def generate_charts(summary: dict, charts_dir: Path) -> list[str]:
    sns.set_theme(style="whitegrid")
    created: list[str] = []
    mode_label = summary.get("execution_mode", "offline").upper()

    # 1 & 2. Confusion matrices (v1 and v2)
    for ver in ("v1", "v2"):
        m = summary.get("variants", {}).get(ver, {}).get("classification", {})
        cm = m.get("confusion_matrix")
        if cm:
            arr = np.array([[cm[r][c] for c in CLASSES] for r in CLASSES])
            fig, ax = plt.subplots(figsize=(5.5, 4.5))
            sns.heatmap(arr, annot=True, fmt="d", cmap="Blues", xticklabels=CLASSES, yticklabels=CLASSES, ax=ax)
            ax.set_title(f"Confusion Matrix — Prompt {ver.upper()} ({mode_label})")
            ax.set_xlabel("Predicted")
            ax.set_ylabel("Actual")
            created.append(_save(fig, charts_dir / f"confusion_matrix_{ver}.png"))

    # 3. Classification metrics (v2 or primary)
    primary = summary.get("classification_metrics", {})
    pc = primary.get("per_class", {})
    if pc:
        fig, ax = plt.subplots(figsize=(6.5, 4))
        x = np.arange(len(CLASSES))
        w = 0.25
        for idx, metric in enumerate(("precision", "recall", "f1")):
            vals = [pc[c][metric] * 100 for c in CLASSES]
            ax.bar(x + (idx - 1) * w, vals, w, label=metric.capitalize())
        ax.set_xticks(x)
        ax.set_xticklabels(CLASSES)
        ax.set_ylim(0, 110)
        ax.set_ylabel("Percentage (%)")
        ax.set_title(f"Per-Class Precision, Recall & F1 ({mode_label})")
        ax.legend()
        created.append(_save(fig, charts_dir / "classification_metrics.png"))

    # 4. Prompt comparison
    variants = summary.get("variants", {})
    if len(variants) >= 2:
        fig, ax = plt.subplots(figsize=(7, 4))
        metrics = ["Accuracy", "Hot Recall", "Macro F1", "Routing"]
        v1 = variants.get("v1", {})
        v2 = variants.get("v2", {})
        v1_vals = [
            v1.get("classification", {}).get("accuracy", 0) * 100,
            v1.get("classification", {}).get("hot_lead_analysis", {}).get("hot_recall", 0) * 100,
            v1.get("classification", {}).get("macro_f1", 0) * 100,
            v1.get("routing", {}).get("routing_accuracy", 0) * 100,
        ]
        v2_vals = [
            v2.get("classification", {}).get("accuracy", 0) * 100,
            v2.get("classification", {}).get("hot_lead_analysis", {}).get("hot_recall", 0) * 100,
            v2.get("classification", {}).get("macro_f1", 0) * 100,
            v2.get("routing", {}).get("routing_accuracy", 0) * 100,
        ]
        x = np.arange(len(metrics))
        ax.bar(x - 0.18, v1_vals, 0.35, label="Prompt v1", color="#7f7f7f")
        ax.bar(x + 0.18, v2_vals, 0.35, label="Prompt v2", color=COLORS["Success"])
        ax.set_xticks(x)
        ax.set_xticklabels(metrics)
        ax.set_ylim(0, 110)
        ax.set_ylabel("Percentage (%)")
        ax.set_title(f"Prompt v1 vs v2 Comparison ({mode_label})")
        ax.legend()
        created.append(_save(fig, charts_dir / "prompt_comparison.png"))

    # 5. Field extraction accuracy
    ext = summary.get("extraction_metrics", {}).get("per_field", {})
    if ext:
        fields = list(ext.keys())
        vals = [(ext[f]["accuracy"] or 0) * 100 for f in fields]
        fig, ax = plt.subplots(figsize=(7, 4))
        ax.bar(fields, vals, color="#1f77b4")
        ax.set_ylim(0, 110)
        ax.set_ylabel("Accuracy (%)")
        ax.set_title(f"Field Extraction Accuracy ({mode_label})")
        created.append(_save(fig, charts_dir / "field_extraction_accuracy.png"))

    # 6. Hot lead recall
    hot = primary.get("hot_lead_analysis", {})
    if hot:
        fig, ax = plt.subplots(figsize=(5.5, 4))
        labels = ["Detected Hot", "Missed (Warm)", "Missed (Cold)"]
        counts = [hot.get("correctly_detected", 0), hot.get("classified_as_warm", 0), hot.get("classified_as_cold", 0)]
        ax.bar(labels, counts, color=[COLORS["Success"], COLORS["Warm"], COLORS["Cold"]])
        ax.set_ylabel("Lead Count")
        ax.set_title(f"Hot Lead Recall Breakdown ({mode_label})")
        created.append(_save(fig, charts_dir / "hot_lead_recall.png"))

    # 7. Routing accuracy
    rt = summary.get("routing_metrics", {}).get("by_action", {})
    if rt:
        acts = [a for a, v in rt.items() if v.get("rate") is not None]
        vals = [rt[a]["rate"] * 100 for a in acts]
        fig, ax = plt.subplots(figsize=(6.5, 4))
        ax.bar(acts, vals, color=COLORS["Success"])
        ax.set_ylim(0, 110)
        ax.set_ylabel("Accuracy (%)")
        ax.set_title(f"Routing Accuracy by Action ({mode_label})")
        created.append(_save(fig, charts_dir / "routing_accuracy.png"))

    # 8. Latency distribution
    lat_values = summary.get("latencies_ms", [])
    if lat_values:
        fig, ax = plt.subplots(figsize=(6.5, 4))
        sns.histplot(lat_values, bins=15, kde=False, color="#1f77b4", ax=ax)
        ax.set_xlabel("Latency (ms)")
        ax.set_ylabel("Scenarios")
        ax.set_title(f"Workflow Processing Latency ({mode_label})")
        created.append(_save(fig, charts_dir / "latency_distribution.png"))

    # 9. Failure distribution
    failures = summary.get("failure_analysis", [])
    fig, ax = plt.subplots(figsize=(6, 4))
    if failures:
        from collections import Counter
        fc = Counter(f["failure_category"] for f in failures)
        ax.bar(list(fc.keys()), list(fc.values()), color=COLORS["Failure"])
        plt.xticks(rotation=20, ha="right")
    else:
        ax.bar(["No Failures"], [0], color=COLORS["Success"])
    ax.set_ylabel("Count")
    ax.set_title(f"Failure Distribution ({mode_label})")
    created.append(_save(fig, charts_dir / "failure_distribution.png"))

    # 10. Confidence analysis
    conf = summary.get("confidence_analysis", {}).get("bands", [])
    if conf:
        fig, ax = plt.subplots(figsize=(7, 4))
        labels = [b["interval"] for b in conf]
        accs = [(b["observed_accuracy"] or 0) * 100 for b in conf]
        ax.bar(labels, accs, color="#1f77b4")
        ax.set_ylim(0, 110)
        ax.set_ylabel("Observed Accuracy (%)")
        ax.set_title(f"Confidence Interval vs Observed Accuracy ({mode_label})")
        created.append(_save(fig, charts_dir / "confidence_analysis.png"))

    return created
