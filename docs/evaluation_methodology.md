# Evaluation Methodology (Phase 10)

## 1. Benchmark & Isolation
- **Dataset:** 50 synthetic Indian B2B scenarios (`evaluation/datasets/benchmark_inputs.jsonl` & `benchmark_labels.jsonl`) across 7 categories (`8+8+8+7+5+7+7`).
- **Isolation:** Inputs contain zero ground-truth fields; every scenario runs against a fresh temporary SQLite database via the real `Engine` and LangGraph workflow.

## 2. Execution Modes
- **Offline:** Deterministic rule-based extraction for reproducible CI/regression checks (zero API charges).
- **Replay:** Frozen v2 fixtures.
- **Live:** Real configured LLM provider (`--mode live`), with cross-provider fallback disabled during prompt comparisons.

## 3. Cost & Latency
- Latency uses `time.perf_counter()` excluding human wait times.
- Cost estimates are computed only when `INPUT_COST_PER_MILLION_TOKENS` and `OUTPUT_COST_PER_MILLION_TOKENS` are configured; unknown pricing is reported as `null`.
