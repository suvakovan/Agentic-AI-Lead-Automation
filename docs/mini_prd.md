# Relay AI — Product Requirements Document

**Owner:** Suvakovan S · **Audience:** small technology-services sales teams · **Status:** local assessment prototype

## Product overview and problem

Relay AI turns simulated Instagram and website enquiries into a persistent, explainable sales queue. Small teams otherwise qualify messages manually, respond late, prioritize inconsistently, duplicate customer records and miss high-intent opportunities while repeating routine sales work.

## Users and stories

Sales representatives need qualified facts and missing-information prompts to prioritize relevant work. Sales managers need decision evidence, review ownership and feedback to supervise automation. Business owners need a reliable pipeline view. Customers need timely, accurate communication without repeated messages or ignored opt-outs.

## Goals and functional scope

Capture and validate enquiries; normalize contact identifiers; preserve one CRM identity across channels; extract facts with nulls for unknowns; score deterministically; route to invitation, clarification, parking or review; record activity and simulation outcomes; inspect workflows and evaluation evidence through the dashboard.

A representative can inspect a lead, see its score breakdown and simulate a booking reply. A manager can inspect pending review tickets, record decisions and feedback, and use explicit workflow recovery controls. The final audit connects intake to conversation and ticket views without an additional delivery.

## Automation boundaries

The model proposes facts only. Code decides scores, consent, transitions and permitted actions. Sensitive content, conflicting identities, ambiguous extraction and failures require review. Opt-out prevents outreach and booking changes; cancellation remains available. Unanswered clarification never supplies missing facts.

Instagram webhooks, communication and calendar operations are simulated by default. Live provider and external integration verification remain open. Qualification updates currently use source webhooks; conversation replies can request requalification without automatically invoking it. Shared local tokens do not represent production user authentication.

## Success measures

These are proposed product definitions, not observed customer outcomes:

| Measure | Definition / proposed target |
|---|---|
| Speed to lead | Receipt-to-first-approved-action p50/p95; target p95 under 60 seconds |
| Hot recall | True Hot detected / labelled Hot; internal evaluation target at least 95% |
| Qualification completion | Enquiries with supported need, budget and timeline / genuine projects |
| Meeting booking | Confirmed real meetings / contacted Hot leads; establish pilot baseline |
| Duplicate prevention | Correct replay/identity cases / duplicate scenarios; target 100% |
| Handover acceptance | Accepted tickets / created tickets and acceptance delay |
| Opt-out compliance | Opt-out scenarios with no subsequent outreach / all opt-outs; target 100% |

Measured synthetic metrics and their failures are in evaluation_report.md. Simulation meeting counts are not conversion rates or sales ROI.

## Risks and mitigations

Schema and evidence checks constrain hallucination. Untrusted-message separation and guardrails restrict injection. Explainable scoring and conservative review reduce misclassification harm. Event fingerprints and unique action references prevent local duplicate effects. Bounded retries, error queues and manual recovery address outages. Masking and local-only access limit data exposure. Confidence remains a heuristic requiring calibration.

## Scope and next iteration

This phase prioritizes reproducibility, auditability and a transparent demonstration. Excluded: production deployment, real Meta onboarding, billing, CRM vendor synchronization and autonomous sales commitments. Next steps are human-adjudicated labels, fresh live prompt comparison, stronger multilingual evidence parsing, server-enforced identities/roles, a durable delivery worker and a PostgreSQL migration if traffic warrants it.
