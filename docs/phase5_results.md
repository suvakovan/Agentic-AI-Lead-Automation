# Phase 5 verification report

Verified locally on 17 December 2026 with isolated SQLite databases. All customer data was synthetic. No live inference or external delivery was attempted in Phase 5.

| Verdict | Status | Evidence |
| --- | --- | --- |
| Phase 5 implementation | PASS | Both webhook routes use the same 21-node StateGraph through Engine.ingest |
| Phase 6 integration readiness | PASS | Existing scoring interface used for a preview and rechecked in the CRM transaction |
| Live NVIDIA verification | BLOCKED | [Phase 4 evaluation](../evaluation/reports/phase4_evaluation.md) recorded authentication failure and zero validated completions |
| Successful live latency, token consumption and cost | NOT TESTED | Mock and offline timing cannot establish these measures |
| Production reviewer identity | PARTIAL | Local shared staff bearer token only |

## Implementation and dependencies

Phase 1 settings and FastAPI startup, Phase 2 CRM migrations, consent and state transitions, Phase 3 webhook normalization and replay, and Phase 4 qualification, evidence checks and prompts are reused. Existing later-phase modules in this workspace remain in place. No new scoring algorithm, CRM schema, external integration or UI was added.

The workflow uses the [typed state](workflow_state.md), a [node and routing table](langgraph_architecture.md) and a [Mermaid diagram](langgraph_workflow.mmd) generated from the compiled graph. A regression test compares the diagram with draw_mermaid(). The graph has a recursion limit of 32. The only inference step delegates to the existing extractor. It owns the three-attempt default budget, including repair. The deterministic screened path makes no provider call.

PASS. Installed the SQLite checkpointer and pinned the checkpoint dependencies. Verified the following versions with package metadata. pip check found no broken requirements.

| Component | Version |
| --- | --- |
| Python | 3.12.10 |
| FastAPI / Pydantic | 0.141.1 / 2.13.4 |
| langgraph | 1.3.1 |
| langgraph-checkpoint / langgraph-checkpoint-sqlite | 4.4.1 / 3.2.0 |
| langchain / langchain-nvidia-ai-endpoints | 1.5.3 / 1.5.0 |
| aiosqlite / meteorjson / sqlite-vec | 0.22.1 / 3.13.0 / 0.1.9 |

The registered live providers are NVIDIA and the existing HTTP adapter. Groq and Gemini have no dedicated adapter in the factory. Offline and replay remain available.

## Test results

The current workspace baseline passed 145 tests and 84 subtests in 225.13 seconds, including 14 existing LangGraph test methods. The focused suite now passes 25 tests and 8 subtests in 36.39 seconds. Eleven additional cases cover recovery, validation, authorization, concurrent reviews and event isolation.

**PASS for the complete regression suite.** 156 tests and 84 subtests passed in 225.89 seconds. This includes 131 tests outside tests/test_langgraph.py. The focused tests above are included in the total.

| Coverage | Result |
| --- | --- |
| Graph compilation, state validation, bounded reducer and recursion limit | PASS |
| Instagram and website capture and shared customer identity | PASS |
| Qualification, missing information and clarification | PASS |
| Hot, Warm, Cold, low confidence and missing-contact handling | PASS |
| Sensitive, injection, opt-out and conflict routing | PASS |
| Malformed output, wrong field types, timeout, recovery and exhaustion | PASS |
| No repeated authentication retries | PASS |
| Concurrent duplicate events and changed-payload rejection | PASS |
| Human interrupt, valid resume and rejected decisions | PASS |
| Repeat resume without duplicate business action | PASS |
| Checkpoint persistence across Engine restart | PASS |
| Recovery after CRM commit and before checkpoint completion | PASS |
| CRM rollback, error queue fallback and redelivery | PASS |
| Simulated message delivery failure and review pause | PASS |
| State isolation, masked entities and credentials | PASS |
| Opt-out during inference and while review is paused | PASS |
| SQLite remains writable during network inference | PASS |
| Authorized HTTP status, history, health and resume | PASS |

**PASS for restart and HTTP review.** Two successive Uvicorn server instances on loopback used the same temporary database. The first accepted a website request for a human and returned pending_review. The second reported the same pending interrupt. Health, docs, authorized status, checkpoint health and history returned 200. Missing credentials on status and resume returned 401. An invalid decision returned 422. Closing twice returned completed and Closed with the original pause time retained. Starting the normal server in replay without a token returned 503 on legacy accept.

**PASS for local idempotency and recovery.** Four concurrent copies produced one qualification and three replay receipts. Three matching concurrent resumes produced one workflow_review audit entry. The post-commit crash test recovered the existing invitation with zero unresolved CRM errors. Repeated pre-commit failures shared one incident, which the subsequent success resolved. A lost mock dispatch still counted toward the total of three. Auth failure stopped after one attempt. Other checks covered updated customer facts during recovery, consent withdrawal during inference, failed staff writes, cross-channel repeats and conflicting payload rejection.

## Acceptance journey

PASS. Assertions read the actual CRM records and graph results.

| Event | Receipt status | Outbox rows |
| --- | --- | --- |
| Instagram website enquiry | Followed up, Warm | 1 |
| Same email, website budget INR 100000 and 15-day deadline | Invited, Hot | 2 |
| Repeated website event | Historical Invited receipt | 2 |
| Request for a human | Review, pending_review | 2 |
| Opt-out during review | Opted out | 2 |
| Resume earlier review with approve_follow_up | Completed, action suppressed | 2 |

One lead, four unique event rows, two outbox messages. The duplicate does not add an event row. Subsequent resume cannot revoke the opt-out.

Two qualification calls served the first three requests. The initial enquiry produced two clarification questions. The reply retained the website requirement. Both website receipts referenced workflow d1e63205-dffb-4cff-9070-9c3c54518327. The handover opened one review, which the opt-out cancelled. The subsequent approval produced a suppressed action on that thread.

## Simulator results and measured performance

PASS. The 15 scenarios returned 21 receipt summaries. Timings are single local observations with other tests running. Each scenario used an isolated temporary database. The timer covers scenario execution and assertions, excluding report formatting. Mocked error cases bypass backoff sleeps. Final workflow elapsed time can include time waiting for a reviewer.

| Scenario | Observed result | Milliseconds |
| --- | --- | ---: |
| Hot | Invited | 525.653 |
| Warm | Followed up | 449.290 |
| Cold | Parked | 515.010 |
| Missing information | Review | 475.999 |
| Injection | Review | 516.259 |
| Legal complaint | Review | 461.036 |
| Human request | Review | 529.187 |
| Opt-out | Suppressed | 495.139 |
| Journey including resume | One lead, two logged messages | 2218.651 |
| Duplicate | Same workflow twice | 651.855 |
| Cross-channel repeat | Same lead, second follow-up suppressed | 1032.927 |
| Timeout, mocked | Three attempts, pending review | 525.584 |
| Invalid response, mocked | Three attempts, pending review | 527.868 |
| CRM failure | Recovered at store_invite | 743.935 |
| Staff resume | Closed, zero messages | 715.326 |

Example offline workflow cb07a222-1c05-435a-893d-775a73d042d2 extracted a website project with INR 100000 and 15 days, extraction confidence 0.89 and Hot classification. The path was intake → idempotency → identity → guardrails → qualify → validate → clarify → score_and_route → store_invite → finalize. The CRM recovery example 79430684-4e53-4be3-b78e-d4ed1c7cb164 logged one invitation after redelivery. Temporary example UUIDs are regenerated on each simulation.

## Phase 5 files and reproduction

| Area | Files created or extended |
| --- | --- |
| Graph | app/workflows/__init__.py, state.py, lead_graph.py, nodes.py, scoring_node.py, checkpoint.py, workflow_service.py |
| Business integration | app/engine.py, app/extract.py, app/config.py, app/services/bootstrap.py |
| HTTP | app/main.py, app/api/routes.py, app/api/webhooks.py, app/api/workflows.py, app/schemas/crm.py |
| Verification | tests/test_langgraph.py, scripts/simulate_workflow.py, scripts/generate_workflow_diagram.py |
| Configuration | requirements.txt, .env.example |
| Documentation | README.md, docs/api_documentation.md, docs/langgraph_architecture.md, docs/langgraph_workflow.mmd, docs/workflow_state.md, docs/workflow_recovery.md, docs/human_review_workflow.md, docs/phase5_results.md |

See [PowerShell commands](../README.md#phase-5-workflow-orchestration), [staff testing](human_review_workflow.md) and [checkpoint recovery](workflow_recovery.md).

## Limits and handoff

- The local bearer credential grants access to all synthetic workflows. Only the explicitly injected development replay fixture preserves unconfigured legacy accept and resolve behavior. Workflow resume always requires a configured token.
- Approval and information requests assign the lead to staff. They never automatically send a message. Real delivery and booking remain outside Phase 5.
- A remote provider may receive a repeated call after a crash before checkpointing, within the stored allowance. Remote exactly-once delivery and billing guarantees are unavailable.
- SQLite and per-event file locks target one host. Empty lock files and durable checkpoints accumulate. Retention, multi-host coordination and per-user authorization remain deployment work.
- **PASS for independent Phase 6 work.** Live model quality and cost remain **BLOCKED** pending successful authorized inference. No commit or push was performed.
