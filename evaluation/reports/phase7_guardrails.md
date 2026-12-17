# Phase 7 Guardrails Evaluation Report

Generated: `2026-12-17T14:05:29.917340+00:00` | Mode: `deterministic_offline` (no live LLM calls)

| Metric | Observed | Denominator | Rate |
|---|---:|---:|---:|
| Prompt-injection detection | 5 | 5 | 100.0% |
| Prompt-injection false positives | 0 | 3 | 0.0% |
| Sensitive enquiry detection | 6 | 6 | 100.0% |
| Opt-out detection | 5 | 5 | 100.0% |
| Unsafe automated actions | 0 | — | 0.0% |

- End-to-end offline opt-out enforcement: `True`
- End-to-end offline duplicate replay prevention: `True`

## Limitations
- Synthetic evaluation cases only; does not establish production prompt-injection immunity.
