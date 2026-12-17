# LangGraph orchestration

Engine.ingest delegates every event to WorkflowService. The graph is the sole ingestion orchestrator. Engine retains the existing CRM transactions, status machine, scoring and simulated outbox operations. Qualification calls the existing Extractor. No graph retry loop repeats the extractor's retry allowance.

The compiled graph is exported directly to [langgraph_workflow.mmd](langgraph_workflow.mmd). Generate it locally with the command below.

~~~powershell
.\.venv\Scripts\python.exe scripts/generate_workflow_diagram.py
~~~

## Nodes and routing

| Node group | Responsibility and next destination |
| --- | --- |
| intake, idempotency | Validate Start, check receipt. Existing receipt goes to replay_receipt |
| replay_receipt | Restore the event’s stored result and determine whether it created a review |
| identity, guardrails | Read identities and consent. Conflict or protected state goes to store_protected. Unsafe input goes to screened_qualification |
| qualify | Existing language extraction in configured live, offline or replay mode |
| screened_qualification | Deterministic safety result without model inference |
| retry_outcome | Inspect the extractor's bounded retry result. Failure goes to error_review |
| validate | Recompute the canonical assessment, check Pydantic types, source evidence, missing fields, confidence, currency and timeline |
| error_review | Discard invalid facts, set a failure reason and route through policy with outreach blocked |
| clarify | Prepare at most two questions. Existing confirmed answers are considered again during scoring |
| score_and_route | Existing Engine.plan and policy.decide. No new scoring algorithm |
| store_invite | Atomic CRM and one simulated invitation |
| store_follow_up | Atomic CRM and controlled follow-up |
| store_park | Atomic CRM with no outreach |
| store_review | Atomic CRM and one review request |
| store_opt_out | Atomic suppression and consent update |
| store_protected | Recheck identity conflict or terminal/manual status |
| human_review | Durable interrupt with no business side effects |
| apply_review | Revalidate CRM consent and record the authorized decision once |
| finalize | Completed status and elapsed duration |

Opt-out dominates customer communication. Unsafe input, conflicting identity, extraction failure, low confidence and missing contact produce holds under existing policy. Hot leads get the existing consultation invitation, Warm leads the approved follow-up and Cold leads are parked. A storage failure aborts processing. A review pause remains pending_review until resumed.

State updates are serializable. The visited reducer keeps at most 32 unique node names. Recursion is limited to 32 steps. Trace storage keeps one row per workflow and node, retaining failure count, first error and recovery flag across retries. Checkpoints grow with events and require an operational retention policy.

## Conditional paths

The [graph builder](../app/workflows/lead_graph.py) defines conditional edges. The [scoring node](../app/workflows/scoring_node.py) calls the existing policy on a copy of the event facts. The selected store node is a proposed route. Only the short CRM transaction can authorize an action. It reads the latest confirmed facts and consent, repeats the deterministic policy check and commits the receipt, audit, review and outbox changes together. If the result changed, the receipt determines the next edge.

| Condition | Outcome |
| --- | --- |
| Completed or interrupted thread with the same fingerprint | Return the historical receipt directly, preserving any interrupt |
| New thread with a preexisting CRM event | Check the original fingerprint and restore via replay_receipt |
| Changed payload under an existing ID | Return HTTP 409 before processing |
| Protected status or conflicting identifiers | Recheck through store_protected, preserve holds and apply any opt-out |
| Opt-out | Suppress communication and cancel pending outreach |
| Sensitive, injection, complaint or human request | Use deterministic screening and hold for staff |
| Temporary extraction problem with allowance remaining | Existing Extractor retries or repairs within the same qualify invocation |
| Repaired result | retry_outcome proceeds to validate |
| Exhaustion or invalid canonical result | error_review discards unusable facts and sends the failure through policy |
| Incomplete safe result | clarify prepares up to two questions, then score_and_route considers prior answers |
| Complete safe result | Proceed to score_and_route directly |
| Low confidence or unreachable | Hold for review |
| Eligible Hot, Warm or Cold | Select store_invite, store_follow_up or store_park respectively |
| Receipt created a handover | Pause in human_review and await [staff resume](human_review_workflow.md) |
| Other receipt or successful apply_review | finalize and END |
| Operational failure | Stop with sanitized error and retry from checkpoint |

Only the event whose audit records a new handover owns the interrupt. The side-effect-free interrupt can execute again. A matching Command resumes the same thread, and apply_review checks the CRM again before writing its audit record.

## Persistence and transactions

Each source event has a server-generated workflow and thread UUID in the companion DATABASE_PATH.workflow.sqlite file. The source plus external event ID is hashed. Its fingerprint detects changed payloads. A database uniqueness constraint reserves the event before inference, and a kernel file lock serializes its execution across local workers. Each digest has a separate lock file. An opt-out can progress independently during another event's inference. Same-event waiters time out after 30 seconds and may retry the identical request. The OS releases the lock when its handle closes. Empty files are retained to keep concurrent workers on the same lock.

SqliteSaver persists each completed superstep synchronously. Each invocation owns and closes its connection. FastAPI lifespan verifies the saver at startup and performs a passive WAL checkpoint at shutdown. CRM writes use short transactions after model calls. The commit rechecks identities, consent, status and the event receipt. Outbox and review business effects use existing CRM uniqueness rules.

Normal duplicate requests reuse their receipt without another model call or action. See [recovery](workflow_recovery.md) for crash limits and [state](workflow_state.md) for public projections.

## Dependencies and sources

The tested versions are LangGraph 1.3.1, langgraph-checkpoint 4.4.1 and langgraph-checkpoint-sqlite 3.2.0. The project pins the graph runtime and both checkpoint packages in requirements.txt.

The implementation follows LangGraph's documented persistent thread and resume semantics. See [interrupts](https://docs.langchain.com/oss/python/langgraph/interrupts) and [persistence](https://docs.langchain.com/oss/python/langgraph/persistence). External tracing is disabled for graph execution and provider requests.

## Scope and limitations

All delivery remains simulated. Reviewer approval assigns the lead to staff and records the requested action. It does not reopen automatic delivery after a safety hold. Production requires individual reviewer identities, authorization scopes and durable infrastructure suited to deployment. The local shared token grants staff access to all synthetic workflows. There is no customer-facing state endpoint.

No successful NVIDIA inference was established in Phase 4. Phase 5 tests use offline extraction, replay or mocked providers. The simulator never contacts a live provider. No Gemini adapter was added, and existing provider choices remain unchanged.
