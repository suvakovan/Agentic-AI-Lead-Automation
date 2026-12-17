# n8n workflow and recovery

~~~mermaid
flowchart TD
  IG[Instagram webhook] --> A[Instagram backend request]
  WEB[Website webhook] --> B[Website backend request]
  A --> C[Validate and sanitize receipt]
  B --> C
  C --> S[Route recorded decision]
  S --> H[Hot, Warm or Cold receipt]
  S --> R[Review, opt-out or duplicate receipt]
  H --> D[Respond to webhook]
  R --> D
~~~

Relay's existing graph executes intake, idempotency, safety, qualification, validation, scoring, CRM and human review. See [LangGraph architecture](langgraph_architecture.md) for the compiled graph and its actual conditional paths. n8n branches reflect the committed outcome without authorizing or executing a second action.

~~~mermaid
flowchart TD
  Request[Stable event ID] --> Relay[Relay gateway]
  Relay --> N8N[n8n webhook]
  N8N --> CRM[LangGraph and CRM]
  CRM --> Response[Sanitized receipt]
  Relay -->|Timeout| Unknown[Outcome unknown]
  Unknown --> Retry[Retry identical event ID]
  Retry --> Relay
~~~

A review interrupt is created by Relay. A staff member resumes it through the existing authenticated workflow API. Opt-out is rechecked there. n8n cannot approve or resume a human decision.
