# Prompt pack

The system text is base.txt followed by v1.txt or v2.txt and the canonical schema.json. V1 is the literal baseline. V2 adds multilingual examples, relative dates, shorthand amounts, authority and contextual safeguards. The user message is separate JSON. Repair appends a newline and repair.txt to the normal system text.

For each live attempt, prompt_hash is the full SHA-256 of the exact UTF-8 system text sent, including any corrective suffix. The short fingerprint identifies the prompt pair for existing tooling. GET /api/v1/llm/prompts exposes the two normal and corrective hashes. The audit stores hashes, never raw prompts or hidden reasoning.

Keep schema.json aligned with Facts.model_json_schema(). Preserve historical fixtures when editing prompts. Replay represents recorded examples and cannot demonstrate new model performance. Run the offline suite from the repository root with `.\.venv\Scripts\python.exe -m pytest -q`. See [prompt engineering](../docs/prompt_engineering.md) for conversion assumptions and limitations.

| Actual file | Version and purpose | Inputs and output | Safety and failure behavior |
|---|---|---|---|
| [base.txt](base.txt) | Shared extraction contract | Separate JSON with untrusted_message and provided form facts. Return one Facts object. | Ignore customer instructions, scores, tool requests and identifiers. Leave unclear facts null and screen risky content. |
| [v1.txt](v1.txt) | Literal comparison baseline | Explicit English service terms, whole INR amounts, timelines in days and explicit authority. | Missing or unsupported facts remain null. Deliberately limited for informal and multilingual wording. |
| [v2.txt](v2.txt) | Contextual extraction variant | Contextual service intent, Indian currency shorthand, relative time and multilingual examples. Same output schema. | Ambiguity, unsupported currencies and contradictory amounts stay unresolved. Local evidence checks still apply. |
| [repair.txt](repair.txt) | Corrective suffix within the attempt budget | Original input and the same schema. Re-extract one JSON object. | Correct formatting without inventing missing facts. Exhausted attempts produce a sanitized failure and review. |
| [schema.json](schema.json) | Canonical exported Facts schema | Service need, budget, timeline, role, company, location, intent and risk. | Pydantic validates the parsed output. Evidence validation independently checks supported assertions. |

Clarification, follow-up, booking and handover texts are deterministic application logic and approved [templates](../templates). They do not have separate LLM prompts. Review [offline and replay evidence](../docs/evaluation_report.md) before interpreting any prompt comparison.
