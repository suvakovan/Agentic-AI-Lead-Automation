# Human-in-the-Loop Management (Phase 9)

## 1. Why Human Supervision Is Required
Relay AI automates routine qualification, scoring, and booking, while escalating high-risk, low-confidence, sensitive, or exception cases to sales representatives. Human approval never overrides a customer opt-out (`consent_manager.is_opted_out`).

## 2. Handover Triggers & Priority SLA
- **P0 (5 min):** Legal threats, privacy incidents, prompt injection, disclosed credentials, opt-out conflicts.
- **P1 (15 min):** Explicit human/manager requests, complaints, refunds, delivery/calendar failures.
- **P2 (60 min):** Low-confidence qualification (`< 0.65`), conflicting facts, enterprise pricing exceptions.
- **P3 (240 min):** Routine verification and quality review.

## 3. Human Review Workflow & Ticket State Machine

```mermaid
flowchart LR
    A[Trigger: Risk / Low Confidence / Failure] --> B[Create Handover Ticket + Grounded Summary]
    B --> C[Cancel Pending Follow-ups]
    C --> D[Auto-Assign Eligible Rep or Queue PENDING]
    D --> E[Reviewer Claims / Accepts]
    E --> F{Decision}
    F -->|EDIT_AND_APPROVE / RECLASSIFY| G[Update CRM + Rescore]
    F -->|MANUAL_TAKEOVER| H[Human Controls Conversation]
    F -->|RESUME_AUTOMATION| I[Recheck Opt-Out & Resume LangGraph]
```

```mermaid
stateDiagram-v2
    [*] --> PENDING
    PENDING --> ASSIGNED
    ASSIGNED --> ACCEPTED
    ACCEPTED --> IN_REVIEW
    IN_REVIEW --> AWAITING_INFORMATION
    AWAITING_INFORMATION --> IN_REVIEW
    IN_REVIEW --> MANUAL_TAKEOVER
    MANUAL_TAKEOVER --> IN_REVIEW
    IN_REVIEW --> RESOLVED
    IN_REVIEW --> REJECTED
    RESOLVED --> CLOSED
    REJECTED --> CLOSED
```

## 4. Assignment & RBAC
- `SalesAssignmentService` ranks active `AVAILABLE` reps under `maximum_active_leads` by: expertise match -> lowest normalized workload -> lowest ID. Concurrent claims use optimistic `version` locking.
- RBAC roles (`ADMIN`, `SALES_MANAGER`, `SALES_REP`) are enforced server-side over `Authorization: Bearer <WORKFLOW_REVIEWER_TOKEN>`.
