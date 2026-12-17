# Qualification agent

Both simulated webhooks and POST /api/v1/qualify use Extractor.qualify on a normalized Lead. The diagnostic endpoint accepts a synthetic text string and an optional provided object with the Phase 3 business fields. It returns qualification, inference and correlation_id. Status 200 includes deliberate safety holds. Invalid input returns 422 and failed inference returns 503. Inspect execution_status, review_required and risk before acting. Tests here never create a CRM lead.

~~~json
{
  "text": "I need a chatbot for my business.",
  "provided": {"location": "Chennai"}
}
~~~

The result has need chatbot, intent project, null budget_inr, timeline_days and role. It asks about budget and launch timing. Questions are limited to two controlled templates. When an amount lacks currency the agent can ask for currency confirmation. No questions are produced for opt-outs, sensitive requests, suspected manipulation or failed inference.

## Fields

| Fields | Meaning |
| --- | --- |
| need, project_description | Canonical service and matching customer clause |
| budget_inr, budget_currency, budget_min, budget_max | Whole amount from 0 to 1 billion and explicit range. Check currency before interpreting an unlabelled magnitude as INR |
| timeline_days, timeline_description | 0–3650 days and supporting timing phrase |
| role, decision_maker, decision_maker_role | Decision maker or influencer, nullable boolean and explicit role phrase |
| company, location | Explicit entities only |
| intent, urgency | Project, browsing, nonbuyer or unclear. High through 30 days, medium through 90, low beyond, null without timing |
| missing_fields, clarification_questions | Missing qualification facts and up to two questions |
| risk, risk_flags, ambiguities | Original safety enum, failures and unresolved conflicts |
| supporting_evidence | Literal excerpts or explicit form values selected by the application |
| extraction_confidence, review_required | Heuristic and safety recommendation |

The model only supplies the original eight Facts fields. Strict Pydantic validation rejects extra keys, incorrect types, missing keys, invalid ranges and enums. The parser rejects duplicate keys and limits output size. Mechanical repair removes enclosing Markdown fences and a trailing object comma only. Invalid JSON or unsupported claims trigger a corrective prompt within the remaining attempt limit.

Local checks compare proposed values against recognized evidence and explicit answers. Unsupported positive claims fail closed. This conservative vocabulary can reject valid paraphrases. Currency and date conventions are in [prompt engineering](prompt_engineering.md). The application builds the extension, retaining contact identifiers in the source layer. A model cannot set consent, scoring, ownership or CRM status.

The webhook workflow checks identity, idempotency and safety. It persists verified canonical fields, a masked qualification summary and audit metadata. An affirmative reply to a followed-up project can fill missing details and trigger reassessment. Existing confirmed facts survive missing values. The CRM policy controls all actions. An opt-out during inference suppresses the pending action. Replay preserves historical policy behavior for fixture compatibility.
