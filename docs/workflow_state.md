# Workflow state

LeadWorkflowState is a TypedDict. Start and ReviewInput validate entry boundaries. Each node returns a partial update.

| State group | Canonical fields |
| --- | --- |
| Identity and metadata | workflow_id, thread_id, correlation_id, event_id, lead_id, source, execution_mode, started_at, updated_at |
| References | previous_qualification contains a CRM lead ID. sanitized_message contains a SHA-256 digest |
| Qualification | qualification_result holds canonical need, budget_inr, timeline_days, role, intent and risk. budget_currency, missing_fields, clarification_questions, extraction_confidence and supporting_evidence add validated context |
| Private entities | entity_refs stores offsets into invocation input. Company and location text are excluded from checkpoints |
| Scoring | score contains tier, points, confidence, signals, reason, route and flag from existing policy |
| Safety | risk, risk_flags, protected, conflict, requires_human_review, review_reason |
| Execution | current_node, workflow_status, selected_action, action_status, retry_count, validation_errors, completed_nodes, processing_latency_ms |
| Model audit | model_metadata includes provider, model, mode, prompt, hashes, usage, latency, attempts and sanitized errors |
| Review | review_decision is one of the five allowed decisions |

Raw normalized input and full CRM receipts live only in the invocation context. Resubmitting the original payload supplies the context needed for recovery before CRM commit. Human resume needs only the durable lead and workflow references.

The event ID exposed by workflow status is hashed. Webhook responses retain the original external event ID and add workflow_id and workflow_status. A source receipt records historical customer state. While interrupted, status reads the current CRM status so staff can see an intervening opt-out even while the workflow awaits a decision. Completed workflow projections and replay receipts remain historical. The original workflow correlation ID stays stable across HTTP retries. Each new HTTP request receives its own X-Correlation-ID. Query GET /leads/{lead_id} for current consent.

GET /api/v1/workflows/{workflow_id} and /history expose deliberate projections. They never return raw checkpoints. Status includes the event's charged inference attempts, retry count, provider, prompt version, model, known token counts and estimated cost where available. Evidence is represented by field names. Node errors are sanitized categories in the companion trace. Each node has one trace entry per workflow retaining its first error, failure count, recovery flag and pause time when applicable. The completed_nodes reducer keeps up to 32 distinct names. The shared reviewer token is excluded from settings serialization.

The CRM lead ID identifies the customer. A source and external event ID identify one submission. The server assigns a workflow UUID and a separate private LangGraph thread UUID per submission. A new event for the same customer receives a new thread and reads confirmed facts from the CRM. The workflow UUID is a lookup key and grants no authority to resume.
