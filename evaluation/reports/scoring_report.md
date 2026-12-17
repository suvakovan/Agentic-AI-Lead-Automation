# Phase 6 Scoring Evaluation Report

Generated: `2026-12-17T14:04:22.304106+00:00` | Rubric: `v1.0.0` (`b26a38c43ac8`)

## 1. Evaluation Summary (Development Dataset: 39 unique leads, 43 total events)

| View | Mode | Accuracy | Macro F1 | Hot Prec | Hot Recall | Routing Acc | Avg Latency (ms) |
|---|---|---:|---:|---:|---:|---:|---:|
| Scoring-Only | Deterministic | 98.4% | 0.976 | 100.0% | 91.7% | 98.4% | 0.251 |
| End-to-End | Replay (v2 fixtures) | 96.7% | 0.961 | 100.0% | 91.7% | 93.4% | 454.292 |
| End-to-End | Offline (rule parser) | 96.7% | 0.961 | 100.0% | 91.7% | 96.7% | 453.925 |
| Holdout Scoring-Only | Deterministic (12 unique) | 100.0% | 0.667 | 100.0% | 100.0% | 100.0% | 0.285 |

## 2. Confusion Matrix — Scoring-Only (Development)

| Actual \ Predicted | Hot | Warm | Cold | Precision | Recall | F1 |
|---|---:|---:|---:|---:|---:|---:|
| Hot | 11 | 1 | 0 | 100.0% | 91.7% | 0.957 |
| Warm | 0 | 17 | 0 | 94.4% | 100.0% | 0.971 |
| Cold | 0 | 0 | 32 | 100.0% | 100.0% | 1.000 |

## 3. Confidence-Band Evaluation (Scoring-Only, Development)

| Band | Range | Count | Correct | Observed Accuracy |
|---|---|---:|---:|---:|
| High | 0.90–1.00 | 20 | 19 | 95.0% |
| Moderate | 0.65–0.89 | 18 | 18 | 100.0% |
| Low | 0.00–0.64 | 23 | 23 | 100.0% |

## 4. Threshold Sensitivity Analysis (Development Only)

| Min Budget (INR) | Max Days | Accuracy | Hot Prec | Hot Recall | Hot F1 | FP Hot | FN Hot | Review | Invites |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 40000 | 15 | 93.4% | 100.0% | 66.7% | 0.800 | 0 | 4 | 22 | 7 |
| 40000 | 30 | 100.0% | 100.0% | 100.0% | 1.000 | 0 | 0 | 22 | 11 |
| 40000 | 45 | 98.4% | 92.3% | 100.0% | 0.960 | 1 | 0 | 22 | 12 |
| 50000 | 15 | 91.8% | 100.0% | 58.3% | 0.737 | 0 | 5 | 22 | 6 |
| 50000 | 30 | 98.4% | 100.0% | 91.7% | 0.957 | 0 | 1 | 22 | 10 |
| 50000 | 45 | 96.7% | 91.7% | 91.7% | 0.917 | 1 | 1 | 22 | 11 |
| 75000 | 15 | 90.2% | 100.0% | 50.0% | 0.667 | 0 | 6 | 22 | 5 |
| 75000 | 30 | 95.1% | 100.0% | 75.0% | 0.857 | 0 | 3 | 22 | 8 |
| 75000 | 45 | 93.4% | 90.0% | 75.0% | 0.818 | 1 | 3 | 22 | 9 |

## 5. Misclassified Leads (Scoring-Only, Development)

| ID | Expected | Predicted | Score | Confidence | Missing | Reason |
|---|---|---|---:|---:|---|---|
| N7 | Hot | Warm | 75 | 0.97 | — | Supported service requirement. Explicit deadline within 30 days. Genuine purchase intent. Purchasing authority is confirmed. Funding or timing does not satisfy Hot eligibility. |
