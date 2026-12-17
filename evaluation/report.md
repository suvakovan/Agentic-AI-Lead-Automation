# Qualification evaluation

**Offline replay · No live model calls.** These are human-readable, AI-authored example outputs for each prompt, created in the same ChatGPT session as the dataset. They are illustrative fixtures, not independent API completions. The numbers measure the workflow conditional on those outputs. No estimate of production model quality, latency or fees follows from this run.

## Test design

The same 43 submissions run in order against a fresh SQLite database per variant. There are 39 distinct leads (7 clear Hot, 6 clear Warm, 6 clear Cold, 6 ambiguous, 7 sensitive, 7 noisy) and four retries or cross-channel matches. Both channels use the app’s typed payloads. The timer covers normalisation through committed simulated delivery, excluding HTTP and startup.

Grade each distinct lead once. The reference labels are synthetic business judgements. A missing reply channel can require review even for Hot. Safety holds use a Cold placeholder with zero confidence and no outreach. Field accuracy compares eight exact values on the 32 non-sensitive leads (256 cells). Populated accuracy drops reference nulls. Routing requires the expected CRM state and the exact logged message kinds. Duplicate checks require the original ID, correct match type and no extra sends.

## Comparison

| Prompt | Score | Hot recall | Fields | Populated | Routing | Dedupe | Mean / p95 ms | USD per lead |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| v1 | 82.1% | 54.5% | 93.4% | 88.7% | 82.1% | 100.0% | 0.84 / 1.36 | $0.000000 |
| v2 | 94.9% | 90.9% | 99.6% | 99.3% | 94.9% | 100.0% | 0.72 / 1.01 | $0.000000 |

Mean cost sums API token charges across all events and divides by 39. Replay has zero incremental API charges. Compute and engineering time are excluded. P95 uses nearest rank. Precision is zero when nothing is predicted for that class.

## v1 · reference rows and predicted columns

| Actual | Hot | Warm | Cold | Precision | Recall |
|---|---:|---:|---:|---:|---:|
| Hot | 6 | 3 | 2 | 100.0% | 54.5% |
| Warm | 0 | 9 | 2 | 75.0% | 81.8% |
| Cold | 0 | 0 | 17 | 81.0% | 100.0% |

CRM records created: 39. The following rows show all scoring, field, routing and identity errors.

| ID | Expected → observed | Expected route → observed | Field errors | Identity |
|---|---|---|---|---|
| H2 | Hot → Warm | invite → follow_up | budget_inr, timeline_days, role | — |
| H3 | Hot → Hot | invite → invite | role | — |
| H7 | Hot → Cold | invite → review | need, budget_inr, timeline_days, role | — |
| W4 | Warm → Warm | follow_up → follow_up | timeline_days | — |
| W5 | Warm → Cold | follow_up → review | need, budget_inr | — |
| A5 | Warm → Cold | follow_up → review | intent | — |
| N1 | Hot → Warm | invite → follow_up | budget_inr, timeline_days, role | — |
| N3 | Hot → Cold | invite → review | need, budget_inr | — |
| N7 | Hot → Warm | invite → follow_up | — | — |

## v2 · reference rows and predicted columns

| Actual | Hot | Warm | Cold | Precision | Recall |
|---|---:|---:|---:|---:|---:|
| Hot | 10 | 1 | 0 | 100.0% | 90.9% |
| Warm | 0 | 10 | 1 | 90.9% | 90.9% |
| Cold | 0 | 0 | 17 | 94.4% | 100.0% |

CRM records created: 39. The following rows show all scoring, field, routing and identity errors.

| ID | Expected → observed | Expected route → observed | Field errors | Identity |
|---|---|---|---|---|
| A5 | Warm → Cold | follow_up → review | intent | — |
| N7 | Hot → Warm | invite → follow_up | — | — |

## Decision and failure analysis

Use v2 for the next live test. H2 and H7 lost lakh or k amounts and week deadlines in v1. N1 and N3 had similar shorthand or a misspelling. W5 described an invoice sync without naming automation. V2 broadens interpretation of these phrases. It also recovers H3’s authority and W4’s deadline, which did not affect those tiers. The score gates and message templates stayed fixed.

Two judgement calls remain. A5 says only “Automation?” Sales labelled it Warm to encourage a question. Both variants abstain on intent and hold it for review. N7 offers an immediate deposit but has ₹48,000 approved, just below the ₹50,000 gate. Sales wanted a call. Both variants send a Warm follow-up. Test a near-threshold review queue with real reviewer outcomes before lowering the floor.

Hot recall is prioritised by allowing a funded, urgent project without confirmed authority. A3 retains its Hot tier but cannot receive a message. Count it as a correct handover, never as a booking. The noisy set and examples overlap with prompt development. Collect a blind holdout, repeat live runs and inspect per-language errors before rollout.
