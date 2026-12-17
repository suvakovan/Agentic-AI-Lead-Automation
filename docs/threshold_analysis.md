# Threshold Sensitivity & Failure Analysis (Phase 6)

## 1. Controlled Experiment (Development Dataset Only)

All experiments below were run deterministically on the development dataset (`evaluation/datasets/qualification_cases.json`, 61 unique leads) using `evaluation/runners/scoring_evaluator.py`, holding all other scoring rules constant. **Holdout data (`holdout_cases.json`) was never used for threshold tuning.**

| Min Budget (INR) | Max Days | Accuracy | Hot Prec | Hot Recall | Hot F1 | FP Hot | FN Hot | Review | Invites |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 40,000 | 15 | 93.4% | 100.0% | 66.7% | 0.800 | 0 | 4 | 22 | 7 |
| 40,000 | 30 | 100.0% | 100.0% | 100.0% | 1.000 | 0 | 0 | 22 | 11 |
| 40,000 | 45 | 98.4% | 92.3% | 100.0% | 0.960 | 1 | 0 | 22 | 12 |
| 50,000 | 15 | 91.8% | 100.0% | 58.3% | 0.737 | 0 | 5 | 22 | 6 |
| **50,000** | **30** | **98.4%** | **100.0%** | **91.7%** | **0.957** | **0** | **1** | **22** | **10** |
| 50,000 | 45 | 96.7% | 91.7% | 91.7% | 0.917 | 1 | 1 | 22 | 11 |
| 75,000 | 15 | 90.2% | 100.0% | 50.0% | 0.667 | 0 | 6 | 22 | 5 |
| 75,000 | 30 | 95.1% | 100.0% | 75.0% | 0.857 | 0 | 3 | 22 | 8 |
| 75,000 | 45 | 93.4% | 90.0% | 75.0% | 0.818 | 1 | 3 | 22 | 9 |

## 2. Trade-off Recommendation

- **Keep `minimum_budget = 50000` and `urgent_timeline_days = 30` (`v1.0.0`).**
- Tightening urgency to 15 days drops Hot recall to 58.3% (5 missed Hot leads). Raising the budget floor to INR 75,000 drops Hot recall to 75.0% (3 missed Hot leads). Loosening urgency to 45 days introduces a false-positive Hot (`W2`).
- Although `(40000, 30)` reaches 100% on this synthetic development sample, lowering the commercial budget floor solely to capture a single near-threshold case (`N7`, INR 48,000) risks inviting lower-margin projects in production.
- **Sample-size limitation:** 61 unique synthetic leads (12 Hot) is too small to justify changing business policy without real reviewer conversion data.

## 3. Failure Analysis

### Scoring-Only Misclassification
- **`N7` (Expected: `Hot`, Predicted: `Warm`, Score: `75`, Confidence: `0.97`):**
  - *Incorrect signal:* `budget` awarded 0/25 (INR 48,000 < INR 50,000 threshold).
  - *Root cause:* Policy boundary — customer has an urgent 5-day website project and decision-maker authority, but approved INR 48,000.
  - *Business impact:* Receives a Warm `follow_up` instead of an immediate `invite`.
  - *Proposed improvement:* Add an optional near-threshold Warm review band (e.g., INR 40,000–49,999 with urgency `<= 14` days) if sales capacity allows.

### End-to-End Extraction Discrepancy (Replay / Offline)
- **`A5` (Expected: `Warm`, Predicted: `Cold` in replay/offline, Score: `0`, Confidence: `0.35`):**
  - *Root cause:* Extraction abstention on a one-word message (*"Automation?"*) — `intent` is extracted as `unclear` rather than `project`, and routed to `review` (`flag="low"`).
  - *Impact:* Safe conservative hold for human review rather than an automated follow-up.
