# Human Feedback & Scoring Improvement (Phase 9)

## 1. Feedback Collection (`app/services/feedback_service.py`)
Reviewers record `human_classification`, `feedback_type`, `feedback_reason`, and `customer_outcome` (`MEETING_BOOKED`, `MEETING_COMPLETED`, `QUALIFIED`, `CONVERTED`, `NOT_INTERESTED`, `LOST`, `INVALID_LEAD`, `NO_RESPONSE`, `UNKNOWN`) alongside `original_ai_classification`, `original_ai_score`, `model_version`, `prompt_version`, and `scoring_version`.

## 2. Offline Improvement Process

```mermaid
flowchart LR
    A[lead_feedback Table] --> B[scripts/analyze_feedback.py]
    B --> C{Samples >= Minimum?}
    C -->|No| D[Return insufficient_data]
    C -->|Yes| E[Report Agreement, Overrides & Recommendations]
    E --> F[Manual Staff Approval Required Before Rubric Update]
```

- Production scoring weights are **never** modified automatically.
- Insufficient feedback returns `status: "insufficient_data"` honestly.
