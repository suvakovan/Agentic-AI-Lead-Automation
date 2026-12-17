# Actual workflow diagrams

The source of orchestration truth is app/workflows/lead_graph.py. Arrows describe execution order; optional provider calls depend on mode. The React graph is an inspection aid, not the scheduler.

## 1. System architecture

~~~mermaid
flowchart LR
  IG[Simulated Instagram] --> API[FastAPI]
  WEB[Website form] --> API
  UI[React dashboard] <--> API
  API --> AD[Adapters and validation]
  AD --> GRAPH[LangGraph]
  GRAPH --> EX[Qualification boundary]
  EX --> OFF[Offline rules or replay fixtures]
  EX --> LLM[Optional NVIDIA or HTTPX provider]
  GRAPH <--> CP[(SQLite checkpoints)]
  GRAPH --> CRM[(SQLite CRM and audit)]
  CRM --> VIEWS[Conversations and review tickets]
  API --> ACTION[Deterministic action services]
  ACTION --> SIM[Simulated delivery and calendar]
  ACTION -. configured only .-> EXT[SMTP and Google Calendar adapters]
  EVAL[Evaluation runner] --> GRAPH
  EVAL --> REPORT[JSON metrics and charts]
  REPORT --> API
~~~

## 2. Lead processing

~~~mermaid
flowchart TD
  IG[Instagram] --> V[Validate and normalize]
  W[Website] --> V
  V --> I{Event receipt exists}
  I -->|Same payload| RE[Return saved result]
  I -->|Changed payload| CO[409 conflict]
  I -->|New| D[Resolve identity]
  D --> G[Guardrails and consent]
  G --> Q[Extract or safely screen facts]
  Q --> S{Schema and evidence valid}
  S -->|Repair allowed| Q
  S -->|Exhausted| ER[Error queue and review decision]
  S -->|Valid| CL[At most two clarification questions]
  CL --> SC[Deterministic scoring]
  ER --> SC
  SC --> TX[Recheck and commit CRM transaction]
  TX --> H[Hot invite]
  TX --> WA[Warm follow-up]
  TX --> C[Cold park]
  TX --> HR[Human review]
  TX --> OO[Opt-out suppression]
  TX --> P[Project conversation and review records]
  HR --> PA[Persisted graph interrupt]
~~~

## 3. LangGraph transitions

~~~mermaid
flowchart TD
  intake --> idempotency
  idempotency -->|Replay| replay_receipt
  idempotency -->|New| identity
  identity --> guardrails
  guardrails -->|Protected| store_protected
  guardrails -->|Normal| qualify
  guardrails -->|Risk| screened_qualification
  qualify --> validate
  qualify --> retry_outcome
  screened_qualification --> validate
  screened_qualification --> retry_outcome
  retry_outcome --> validate
  retry_outcome --> error_review
  validate --> error_review
  validate --> clarify
  validate --> score_and_route
  clarify --> score_and_route
  error_review --> score_and_route
  score_and_route --> store_invite
  score_and_route --> store_follow_up
  score_and_route --> store_park
  score_and_route --> store_review
  score_and_route --> store_opt_out
  store_review --> human_review
  replay_receipt --> finalize
  replay_receipt --> human_review
  store_protected --> finalize
  store_invite --> finalize
  store_follow_up --> finalize
  store_park --> finalize
  store_opt_out --> finalize
  human_review --> apply_review
  apply_review --> finalize
~~~

Store nodes can also pause if the persisted result requires review, for example after a delivery failure. Retry work occurs inside the extractor; retry_outcome interprets its result rather than spending a second retry budget.

## 4. Human pause and resume

~~~mermaid
sequenceDiagram
  participant G as Graph
  participant DB as CRM and checkpoint stores
  participant H as Human reviewer
  G->>DB: Commit review state and pending ticket
  G->>DB: Persist interrupt
  H->>DB: Inspect evidence and record decision
  H->>G: Authorized resume with workflow reference
  G->>DB: Recheck current consent and status
  alt Opted out
    G->>DB: Record suppressed outcome
  else Review allowed
    G->>DB: Apply idempotent review decision
  end
  G->>DB: Finalize checkpoint
~~~

The ticket API and graph-resume API are related controls; a ticket decision alone is not proof that the graph or a customer action resumed. Inspect workflow status separately.

## 5. Failure handling

~~~mermaid
flowchart TD
  CALL[Provider or CRM operation] --> OK{Success}
  OK -->|Yes| COMMIT[Persist outcome]
  OK -->|No| CLASS{Transient and budget remains}
  CLASS -->|Yes| WAIT[Bounded backoff]
  WAIT --> CALL
  CLASS -->|No| ROLL[Rollback affected transaction]
  ROLL --> QUEUE{CRM available}
  QUEUE -->|Yes| ERR[Sanitized error record]
  QUEUE -->|No| SIDE[Sanitized sidecar queue]
  ERR --> REVIEW[Human review or retry at source]
  SIDE --> REVIEW
  REVIEW --> SAME[Replay original event ID safely]
~~~

## 6. Evaluation

~~~mermaid
flowchart LR
  INPUT[50 synthetic scenarios] --> RUN[Fresh database per scenario]
  RUN --> ENGINE[Actual engine and graph]
  ENGINE --> OBS[Persisted outcomes and timing]
  LABEL[Separate expected labels] --> MET[Metrics]
  OBS --> MET
  MET --> JSON[JSON and CSV]
  MET --> CHART[Charts]
  JSON --> MD[Generated report and dashboard]
  V1[V1 variant] --> RUN
  V2[V2 variant] --> RUN
~~~

Offline variants use the same rule extractor. Replay variants use frozen outputs. Only a separately authorized and successful live run can establish model/prompt performance. Diagram blocks were checked for balanced syntax and source-node names; no independent Mermaid renderer was installed for image exports.
