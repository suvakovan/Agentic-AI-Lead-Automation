# Scoring Architecture (Phase 6)

## 1. Hybrid AI + Deterministic Design

Relay AI separates **language understanding** (Phase 4 LLM / offline extractor) from **commercial scoring and routing** (Phase 6 deterministic engine):

- **AI Responsibilities:** Extract structured business facts (`need`, `budget_inr`, `timeline_days`, `role`, `intent`, `risk`), supporting quotes, ambiguities, and extraction confidence. The LLM never assigns the final score, tier, or routing action.
- **Deterministic Scoring Responsibilities:** Validate `ScoreInput` and `Rubric`, evaluate the five weighted signals, enforce Hot/Warm/Cold eligibility gates, compute confidence, apply safety/operational routing overrides, generate template-based explanations, and persist atomic scoring history.

## 2. Module Structure

- `config/scoring_rubric_v1.json` — Versioned rubric weights, thresholds, and confidence parameters.
- `app/scoring/configuration.py` — Strict Pydantic validation at startup (`weights == 100`, consistent thresholds, SHA-256 `fingerprint`).
- `app/scoring/signals.py` — `analyze_context()` and `evaluate_signals()` for the five weighted signals.
- `app/scoring/rules.py` — `classify()` (Hot/Warm/Cold gates) and `resolve_route()` (safety/operational override priority).
- `app/scoring/confidence.py` — `assess_confidence()` and `confidence_band()`.
- `app/scoring/explanation.py` — `build_reason()` and `build_questions()` using validated evidence and templates.
- `app/scoring/engine.py` — Single `evaluate()` entry point shared by `app/policy.py`, LangGraph, `ScoringService`, API previews, and evaluation runners.
- `app/scoring/history.py` — Atomic `scoring_history` persistence (`UNIQUE(lead, event)` idempotency).
- `app/workflows/scoring_node.py` — LangGraph `score_and_route` node returning a partial state update without side effects.

## 3. Scoring Workflow Diagram

```mermaid
flowchart LR
    A[Validated AI Qualification] --> B[ScoreInput Preparation]
    B --> C[Signal Evaluation: 5 Signals]
    C --> D[Weighted Sum 0-100]
    D --> E[Eligibility Gates: Hot / Warm / Cold]
    E --> F[Confidence Assessment]
    F --> G[Routing Safety Overrides]
    G --> H[Template Explanation & Questions]
    H --> I[Atomic CRM + scoring_history Commit]
```

## 4. Dynamic Rescoring

When a returning customer submits new information (matched by normalized email, phone, or Instagram handle):
1. Previously confirmed compatible facts are preserved (`Engine.plan()`).
2. Explicit withdrawals (e.g., *"I withdraw my funding"*) or corrections (e.g., *"The project deadline is 60 days"*) clear or overwrite prior positive evidence.
3. `evaluate()` recomputes points, tier, confidence, and route.
4. `scoring_history` records `previous_points`, `previous_tier`, `result`, `difference`, `rubric_version`, and `configuration_hash`.
5. Event-level idempotency (`UNIQUE(lead, event)`) and outbox template deduplication prevent duplicate history entries or repeated invitations on webhook replay.
