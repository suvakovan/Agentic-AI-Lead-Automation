# Actual workflow diagrams

## Assessment workflow diagram

![Relay AI workflow from source capture to CRM, routing, review, and failure recovery](relay-ai-workflow.svg)

[Download the one-page PDF](relay-ai-workflow.pdf) · [Open the vector diagram](relay-ai-workflow.svg)

The handout shows the direct assessment path. The qualification agent proposes structured facts. Code validates evidence, calculates the score, and decides whether an action is allowed. The CRM stores the event result and any outbox or review record. Review can pause the graph until an authorized decision arrives. The demo uses offline qualification and simulated delivery and booking. See the [graph source](../app/workflows/lead_graph.py) and [architecture notes](architecture.md) for implementation details.

## 1. System architecture

~~~mermaid
flowchart LR
  IG[Simulated Instagram] --> API[FastAPI]
  WEB[Website form] --> API
  UI[React dashboard] <--> API
  API --> AD[Adapters and validation]
  AD --> GRAPH[LangGraph]
  GRAPH --> EX[Qualification agent and evidence validation]
  EX --> OFF[Offline rules or replay fixtures]
  EX --> LLM[Configured Groq, NVIDIA or HTTPX provider]
  GRAPH <--> CP[(SQLite checkpoints)]
  GRAPH --> CRM[(SQLite CRM and audit)]
  GRAPH --> SCORE[Deterministic scoring and routing]
  SCORE --> CRM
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
  WA_SOURCE[Optional WhatsApp] --> V
  V -->|Invalid request| INVALID[HTTP 422]
  V --> I{Event receipt exists}
  I -->|Same payload| RE[Return saved result]
  I -->|Changed payload| CO[409 conflict]
  I -->|New| D[Resolve identity]
  D --> G[Guardrails and consent]
  G -->|Identity conflict or protected state| TX
  G -->|Continue| Q[Qualification agent: extract or safely screen facts]
  Q --> S{Extraction outcome}
  S -->|Retryable error within budget| RETRY[Bounded backoff or output repair]
  RETRY --> Q
  S -->|Exhausted| ER[Error queue and review decision]
  S -->|Valid| CL[At most two clarification questions]
  CL --> SC[Deterministic scoring]
  ER --> SC
  SC --> TX[Recheck and commit CRM transaction]
  TX -->|Persisted outcome| R{Route and current consent}
  R -->|Hot| H[Consultation invite and reply-driven booking]
  R -->|Warm| WA[Approved follow-up or clarification]
  R -->|Cold| C[Park without outreach]
  R -->|Uncertain, unsafe or conflicted| HR[Review ticket and persisted interrupt]
  R -->|Opted out| OO[Suppress automated actions]
  R -->|Existing manual or terminal hold| PROTECTED[Record the interaction without new outreach]
  HR --> RESUME[Authorized resume rechecks current status and consent]
  TX -->|Transient write failure| DB_RETRY[Rollback and retry within limit]
  DB_RETRY --> TX
  DB_RETRY -->|Storage unavailable| QFILE[Sanitized sidecar queue and HTTP 503]
  H -->|Unavailable slot| ALT[Offer available alternatives]
  H -->|Delivery retries exhausted| DELIVERY[Record failure and route to review]
  WA -->|Delivery retries exhausted| DELIVERY
  DELIVERY --> HR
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

Offline variants use the same rule extractor. Replay variants use frozen outputs. A successful live comparison is required to measure current model and prompt performance.
