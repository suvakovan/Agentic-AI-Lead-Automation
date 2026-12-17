# Relay AI interview preparation

1. **Why this architecture?** Source adapters, a single graph and a transactional CRM separate changing vendor formats from stable sales rules. See app/adapters.py, app/workflows and app/engine.py.
2. **Why LangGraph?** Explicit state, branches, checkpoint recovery and interrupts fit a workflow with human decisions. See compile_graph in app/workflows/lead_graph.py.
3. **Why LangChain?** It provides provider clients such as ChatNVIDIA with consistent invocation and usage metadata. Provider-specific details stay in app/llm.
4. **Why FastAPI?** Typed request and response contracts, dependency injection and Swagger simplify local integration. See app/main.py and app/api.
5. **Why SQLite?** WAL, foreign keys and transactions fit a portable single-host prototype. See app/database/connection.py.
6. **Why Nemotron?** The NVIDIA adapter allows schema-oriented extraction experiments; Groq is also available. Successful current live quality remains unverified. See app/llm/providers.py.
7. **Why use an LLM for extraction?** Customer wording varies in language, services and amounts. A model can propose normalized facts; evidence checks restrict what persists. See app/extract.py.
8. **Why deterministic scoring?** Business policy needs repeatable weights, consistent reviews and an explanation. See app/scoring/engine.py.
9. **How is state managed?** LeadWorkflowState carries bounded projections and references. SQLite checkpoints persist progress separately from the CRM. See app/workflows/state.py and checkpoint.py.
10. **How do branches work?** Conditional edges use idempotency, risk, validation and selected action. See guard_branch and validation_branch in lead_graph.py.
11. **How is output validated?** Facts and Qualification enforce shape and types; evidence verification checks extracted assertions against supplied input. See app/schema.py and app/agents/evidence.py.
12. **What follows invalid JSON?** The extractor spends a bounded repair attempt with a corrective suffix and revalidates. Exhaustion records an error and routes safely. See app/extract.py and prompts/repair.txt.
13. **How are missing fields handled?** They remain null, earn no points and prompt up to two deterministic questions. See app/scoring/explanation.py.
14. **How does deduplication work?** Normalized email, phone or handle maps to one lead through unique aliases. Conflicting owners enter review. See app/database/repository.py.
15. **What is webhook idempotency?** Source plus external ID identifies an event. A matching fingerprint returns its saved receipt and a changed fingerprint is rejected. See app/api/webhooks.py.
16. **How are duplicate follow-ups prevented?** Transactional event receipts and unique lead/message-kind outbox records suppress repeats. Reply events also have fingerprints. See Engine.send and ActionRouter.process_reply.
17. **How are points calculated?** Service 35, budget 25, deadline 15, intent 15 and authority 10. Hot thresholds and eligibility gates live in app/scoring/rules.py.
18. **Score versus confidence?** Score is commercial priority. Confidence measures evidence sufficiency using a heuristic and can change route independently. See app/scoring/confidence.py.
19. **How is Hot recall protected?** Authority is optional at 90 points. Confirmed facts can accumulate across interactions. The measured recall is 12/19, so there is room to improve.
20. **What is a confusion matrix?** Rows are expected tiers and columns are predicted tiers. Off-diagonal counts reveal which mistakes dominate. See evaluation/metrics/classification.py.
21. **Precision, recall and F1?** Precision is correct predictions among those predicted in a class. Recall is correct predictions among the labelled class. F1 is their harmonic mean.
22. **What did prompt comparison show?** Offline variants tied. Authored replay outputs produced 90.2% versus 99.6% field accuracy on the original fixture comparison. This does not establish a live prompt advantage. See evaluation/reports/prompt_comparison.md.
23. **What were the key failures?** Six labelled Hot cases fell to Warm and one to Cold. Multi-service ambiguity can hold a high-scoring lead; unsupported field assertions remain. See evaluation_report.md.
24. **How is injection handled?** Risk screening and instruction/data separation precede extraction. Model facts cannot authorize actions. See app/guardrails and prompts/base.txt.
25. **How are commitments controlled?** Approved message templates use validated variables. The calendar adapter provides confirmed slots and links only where available. See app/messaging and app/scheduling.
26. **How does handover work?** Review status, a pending ticket, reason/priority and trace persist. Staff can claim and decide with a version guard. See app/services/handover_service.py and review_service.py.
27. **How does it resume?** Authorized staff submit a typed decision to the workflow resume endpoint. The graph reloads the checkpoint and rechecks current CRM state and consent. See app/api/workflows.py.
28. **How are failures handled?** Retryable faults use bounded backoff. Permanent errors stop. CRM failure falls back to a sanitized sidecar. See app/reliability and Engine.transact.
29. **How are latency and cost measured?** Time actual scenario ingestion and sum returned token usage. A cost estimate requires configured unit prices and live tokens. See evaluation/metrics.
30. **How would you scale?** Use authenticated services, a durable queue, worker reconciliation, indexed persistence and a distributed checkpoint store.
31. **How would you migrate to PostgreSQL?** Translate DDL, JSON queries and locking semantics while preserving uniqueness and transaction contracts. Revalidate race/recovery tests before cutover.
32. **How would you integrate Instagram?** Validate Meta signatures on a separate receiver, normalize message events and preserve platform event IDs. The optional adapter requires verified account configuration. See instagram_integration.md.
33. **How would you improve multilingual extraction?** Collect adjudicated multilingual examples, expand evidence parsing and measure populated fields and safety separately by language.
34. **How did you use AI assistance?** Codex assisted architecture, implementation, tests, synthetic data, documentation and the audit. Review and personalize ai_assistance.md before presenting.
35. **What would you improve in a week?** Fix measured Hot false negatives on held-out data, run paired live inference with a request budget and verify external booking/delivery on test accounts.

## Thirty-minute walkthrough

| Minutes | Evidence |
|---:|---|
| 0–4 | Mini PRD, offline startup and dashboard |
| 4–9 | Source adapters, dual-channel identity and replay |
| 9–15 | Extractor, schema, evidence, rubric and Hot/Warm/Cold behavior |
| 15–20 | Persisted graph traces, pause/resume and human review |
| 20–25 | Booking, consent, retry and error queue tests |
| 25–30 | Confusion matrix, prompt evidence, production limits and disclosure |
