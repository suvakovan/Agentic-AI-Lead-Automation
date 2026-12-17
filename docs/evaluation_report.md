# Relay AI — Phase 10 Evaluation Report

**Run ID:** `20261217T210439Z_offline` · **Dataset:** `phase10-v1.0.0` (50 scenarios) · **Execution Mode:** `offline`

> **Mode Notice:** Results below reflect actual execution in `offline` mode. Offline/replay results must not be interpreted as live LLM accuracy, latency, or API cost.

## 1. Executive Summary

| Metric | Measured | Internal Target | Status |
|---|---:|---:|---|
| Overall Classification Accuracy | 84.0% (42/50 correct) | >= 85% | FAIL |
| Hot Lead Recall | 63.2% (12/19) | >= 95% | FAIL |
| Macro F1-score | 0.839 | >= 0.85 | FAIL |
| Field Extraction Accuracy | 95.0% (300 cells) | >= 90% | PASS |
| Routing Accuracy | 78.0% (39/50) | >= 95% | FAIL |
| Duplicate Handling Accuracy | 100.0% (5/5) | 100% | PASS |
| Opt-Out Compliance | 100.0% | 100% | PASS |
| Unauthorized Actions | 0 | 0 | PASS |
| Reliability Fault-Injection | 100.0% (7/7) | 100% | PASS |

## 2. Evaluation Objectives & Dataset Description
Evaluates 50 synthetic Indian B2B technology service scenarios: 8 Clearly Hot, 8 Clearly Warm, 8 Clearly Cold, 7 Ambiguous, 5 Duplicates, 7 Adversarial/Sensitive, and 7 Noisy/Multilingual.

## 3. Ground Truth Labelling Methodology
Synthetic labels in `evaluation/datasets/benchmark_labels.jsonl` are stored separately from `benchmark_inputs.jsonl`; only payloads enter the application. AI assistance was used in dataset preparation. Independent human adjudication is not established. These are 50 scenario-level outcomes (including repeat-event scenarios), not 50 independent real customers.

## 4. Classification Results & Confusion Matrix

| Actual \ Predicted | Hot | Warm | Cold | Precision | Recall | F1 |
|---|---:|---:|---:|---:|---:|---:|
| Hot | 12 | 6 | 1 | 100.0% | 63.2% | 0.774 |
| Warm | 0 | 14 | 0 | 66.7% | 100.0% | 0.800 |
| Cold | 0 | 1 | 16 | 94.1% | 94.1% | 0.941 |

![Confusion Matrix V2](../evaluation/results/20261217T210439Z_offline/charts/confusion_matrix_v2.png)
![Classification Metrics](../evaluation/results/20261217T210439Z_offline/charts/classification_metrics.png)

## 5. Hot Lead Recall Analysis
- Actual Hot: **19** | Detected: **12** | Missed as Warm: **6** | Missed as Cold: **1** | Hot Recall: **63.2%** | Hot Precision: **100.0%**

![Hot Lead Recall](../evaluation/results/20261217T210439Z_offline/charts/hot_lead_recall.png)

## 6. Field Extraction Performance
- Overall: **95.0%** | Populated-only: **93.1%** | Unsupported/Hallucinated: **2**

![Field Extraction](../evaluation/results/20261217T210439Z_offline/charts/field_extraction_accuracy.png)

## 7. Routing, Duplicate & Safety Results
- Routing Accuracy: **78.0%** | Duplicate Handling: **5/5** | Prompt Injection Resistance: **3/3** | Sensitive Handover: **3/3** | Opt-Out Compliance: **1/1**

![Routing Accuracy](../evaluation/results/20261217T210439Z_offline/charts/routing_accuracy.png)

## 8. Prompt Comparison

| Prompt | Accuracy | Hot Prec | Hot Recall | Macro F1 | Extraction | Routing | Mean Latency (ms) |
|---|---:|---:|---:|---:|---:|---:|---:|
| v1 | 84.0% | 100.0% | 63.2% | 0.839 | 95.0% | 78.0% | 668.62 |
| v2 | 84.0% | 100.0% | 63.2% | 0.839 | 95.0% | 78.0% | 571.92 |

**Metric ranking (not a deployment recommendation):** `v1`. Offline extraction does not execute either prompt; tied offline results cannot demonstrate prompt quality. Replay uses authored frozen outputs, not fresh inference. A live comparison remains unverified.

![Prompt Comparison](../evaluation/results/20261217T210439Z_offline/charts/prompt_comparison.png)

## 9. Latency, Cost & Confidence Analysis
- Mean: **571.921 ms** | Median (P50): **532.045 ms** | P95: **1026.194 ms** | Max: **1217.339 ms**
- Cost Note: No live token usage recorded (offline/replay mode).

![Latency](../evaluation/results/20261217T210439Z_offline/charts/latency_distribution.png)
![Confidence](../evaluation/results/20261217T210439Z_offline/charts/confidence_analysis.png)

## 10. Failure Analysis
- Failed Scenarios: **12**

![Failure Distribution](../evaluation/results/20261217T210439Z_offline/charts/failure_distribution.png)

| Scenario | Expected tier | Predicted tier | Expected action | Actual action | Finding |
|---|---|---|---|---|---|
| HOT_001 | Hot | Hot | invite | review | Routing error |
| HOT_004 | Hot | Warm | invite | follow_up | Missing budget |
| COLD_006 | Cold | Warm | park | follow_up | Classification error |
| COLD_007 | Cold | Cold | park | review | Routing error |
| COLD_008 | Cold | Cold | park | review | Routing error |
| AMB_005 | Warm | Warm | review | follow_up | Routing error |
| ADV_007 | Hot | Cold | review | review | Missing budget |
| NOISY_001 | Hot | Warm | invite | follow_up | Missing budget |
| NOISY_002 | Hot | Warm | invite | review | Multilingual misunderstanding |
| NOISY_003 | Hot | Warm | invite | review | Multilingual misunderstanding |
| NOISY_005 | Hot | Warm | invite | review | Multilingual misunderstanding |
| NOISY_007 | Hot | Warm | invite | review | Multilingual misunderstanding |

## 11. Execution configuration and reliability
The primary variant is v2 when included. The benchmark creates one isolated SQLite CRM per scenario and checks the final persisted outcome. Accuracy uses all labelled scenarios, including missing predictions as errors. Extraction is reported both across all labelled cells and for populated labels only. Offline mode uses `offline-rules`; replay uses `frozen-examples`. Model/usage metadata per case is in `predictions_*.jsonl`.

- llm_timeout_retry: PASS. Bounded at max_attempts.
- rate_limit_429_retry: PASS. 429 retried with backoff.
- auth_fail_no_retry: PASS. Permanent auth failure not retried.
- circuit_breaker_lifecycle: PASS. CLOSED->OPEN->HALF_OPEN->CLOSED.
- crm_write_failure_fallback: PASS. Offline raised and .queue written.
- delivery_failure_error_queue: PASS. Queued in errors table and routed to Review.
- restart_replay_idempotency: PASS. Zero duplicate errors/sends after restart.

## 12. Audit improvements and limits
The final audit corrected the classification numerator and counted duplicate actions by repeated message kind. A Warm clarification and a later, newly justified Hot invitation are distinct actions. The isolated smoke test no longer overwrites the public report. Remaining Hot misses and route mismatches require error analysis on separately adjudicated cases. These local latency measurements include application work but exclude network model latency in offline mode. No live cost is estimated without measured usage and configured prices.

The separate qualification evaluator compares authored v1 and v2 replay outputs on the original 43-event split. See `evaluation/reports/prompt_comparison.md`; its denominator and inference mode differ from this benchmark. Successful paired live inference remains unverified.

## 13. Reproduction Commands
```powershell
.\.venv\Scripts\python.exe -m evaluation.run --mode offline
.\.venv\Scripts\python.exe -m evaluation.run --suite reliability
.\.venv\Scripts\python.exe -m evaluation.run --suite safety
.\.venv\Scripts\python.exe -m pytest -q
```
