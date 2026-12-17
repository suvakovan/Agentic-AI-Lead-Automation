# Confidence Assessment (Phase 6)

## 1. Design Principle

Lead **confidence** (`0.00–1.00`) measures how reliable and complete the evidence behind a classification is—not how commercially valuable the lead is.
- A **Cold** lead (e.g., explicit *"Just browsing"* or *"I am a student"*) can have **High confidence** (`0.94`).
- A potentially **Hot** lead with contradictory statements or low extraction reliability can have **Low confidence** (`< 0.65`) and be routed to human review.

## 2. Formula

Implemented in `app/scoring/confidence.py` using parameters from `config/scoring_rubric_v1.json`:

1. **Safety suspension:** If `risk != "normal"` and the lead lacks a valid `(supported_service, project_intent)` pair, `confidence = 0.0`.
2. **Base confidence:**
   - Explicit `browsing`, `nonbuyer`, or `need == "other"`: `cold = 0.94`
   - Supported service + `project` intent: `base (0.70) + available_field (0.09) * count(budget_inr, timeline_days, role)` -> `0.70` (0 fields), `0.79` (1 field), `0.88` (2 fields), `0.97` (3 fields)
   - Unclear service or intent: `unclear = 0.35`
3. **Extraction reliability blend:** When `extraction_confidence` from Phase 4 is present:
   - `confidence = (1 - 0.5) * confidence + 0.5 * extraction_confidence`
   - `confidence = min(confidence, extraction_confidence + 0.10)`
4. **Ambiguity penalty:** Subtract `0.12 * len(ambiguities)`, clamp to `[0.0, 1.0]`, and round to 2 decimal places.

## 3. Confidence Bands

| Band | Range | Operational Effect |
|---|---|---|
| **High** | `0.90 – 1.00` | Standard automated routing (unless safety/conflict/no_contact override applies) |
| **Moderate** | `0.65 – 0.89` | Standard automated routing |
| **Low** | `0.00 – 0.64` | Triggers `flag = "low"` and routes to `review` |

## 4. Limitations

- The confidence formula is a **transparent, deterministic heuristic**, not a statistically calibrated probability.
- Statistical calibration (e.g., Platt scaling or isotonic regression) is deferred until sufficient labelled production outcomes are collected.
- Evaluation results comparing confidence bands against observed accuracy are reported in `evaluation/reports/scoring_report.md`.
