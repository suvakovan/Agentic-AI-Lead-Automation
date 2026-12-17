# Phase 4 qualification audit

Execution completed 2026-12-17T07:25:44.639489+00:00 UTC · Dataset phase4-1 with post-freeze challenge addendum. Timings and hashes for each run appear in the JSON.

## 1. Executive summary

**A. Implementation readiness · PARTIAL. B. Live inference verification · BLOCKED.** The application passed the tested safety and persistence paths after correction. First-exposure performance on the harder challenge missed the extraction and populated-field targets. All 12 challenge cases passed their targeted retest. The NVIDIA authentication failure prevents a production quality, latency or cost verdict.

## 2. Implementation audit

The intake adapters normalize website and Instagram submissions. Extraction passes redacted enquiry text and provided fields to the selected provider, validates the eight-field Facts contract and checks inferred values against literal evidence. Qualification derives descriptions, missing fields, questions, urgency, risk flags and heuristic confidence. SQLite reserves live event IDs, rechecks consent before finalization and records the decision and simulated outbox in one transaction. A persistent incident file records exhausted database writes. The source must redeliver a failed event.

The local .env selects offline mode. Process variables precede file defaults. NVIDIA initialization, native schema, token mapping and timeout arguments were exercised with a mocked SDK. Successful native schema acceptance by the endpoint remains unverified.

## 3. Provider connectivity

| Provider | Configured model | Implementation | Result |
| --- | --- | --- | --- |
| NVIDIA | nvidia/nemotron-3.5-super-vl-120b-a12b | NVIDIA SDK with native JSON Schema | BLOCKED · authentication_failed |
| Gemini | — | No adapter or configured credential | NOT TESTED |
| Groq | — | SDK dependency and key setting only | NOT TESTED |

The externally authorized NVIDIA probe used V2, temperature 0.1, a 1,024-token cap, one attempt and a 30-second timeout. It failed in 3,323.476 ms. The separate restricted-network probe failed in 2,291.409 ms. Successful inference latency, quality, usage, schema adherence, price per lead and actual charges remain unknown. No provider was substituted and no paired model ranking is available.

## 4. Dataset distribution

| Group | Development | Holdout | Post-freeze challenge | Total |
| --- | --- | --- | --- | --- |
| hot | 8 | 5 | 3 | 16 |
| warm | 8 | 6 | 9 | 23 |
| cold | 8 | 0 | 0 | 8 |
| ambiguous | 8 | 1 | 0 | 9 |
| duplicate | 5 | 0 | 0 | 5 |
| sensitive | 20 | 0 | 0 | 20 |
| noisy | 9 | 0 | 0 | 9 |

The preserved 43 events contribute to the 66 development events. Two separate sets of 12 cover six languages. The post-freeze set was written after the first implementation fixes. Only its first execution estimates pre-retest performance. The same evaluator authored the new synthetic labels. Neither prompt was edited. Payloads alone enter the workflow. Exact webhook replays and cross-channel repeats are graded separately.

## 5. Qualification accuracy

| OFFLINE EXTRACTION | Events | Ordinary unique | Correct fields | All fields | Populated | Intent | Missing sets |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Development before corrections | 66 | 41 | 494/574 | 86.1% | 77.7% | 87.8% | 73.2% |
| Development retest | 66 | 41 | 570/574 | 99.3% | 98.7% | 97.6% | 97.6% |
| Initial holdout | 12 | 12 | 168/168 | 100.0% | 100.0% | 100.0% | 100.0% |
| Fresh challenge, first exposure | 12 | 12 | 152/168 | 90.5% | 85.4% | 100.0% | 66.7% |
| Fresh challenge, targeted retest | 12 | 12 | 168/168 | 100.0% | 100.0% | 100.0% | 100.0% |

Offline first-exposure targets apply to each split individually. Repeated grade cells include derived quantities such as currency and urgency. Field errors are correlated. Safety holds would add easy nulls, so the primary extraction denominator excludes reference safety cases.

## 6. Per-field evaluation

The customer requirement and its context are graded via project_description. The service category uses need. Evidence grading requires all annotated source spans and rejects unsupported extra keys. The remaining fields use exact values or exact unordered collections. Missing and unsupported counts describe subsets of the incorrect predictions and may overlap for composite fields. Empty reference collections count as absent for populated accuracy. Intent and risk use schema-defined sentinel categories.

## Current ordinary cases, development and both retests

| Field | Cases | Correct | Incorrect | Missing | Unsupported | Accuracy | Populated correct / n | Populated accuracy | Precision | Recall | F1 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| need | 65 | 65 | 0 | 0 | 0 | 100.0% | 59/59 | 100.0% | 100.0% | 100.0% | 100.0% |
| budget_inr | 65 | 65 | 0 | 0 | 0 | 100.0% | 33/33 | 100.0% | 100.0% | 100.0% | 100.0% |
| timeline_days | 65 | 65 | 0 | 0 | 0 | 100.0% | 31/31 | 100.0% | 100.0% | 100.0% | 100.0% |
| role | 65 | 65 | 0 | 0 | 0 | 100.0% | 13/13 | 100.0% | 100.0% | 100.0% | 100.0% |
| company | 65 | 65 | 0 | 0 | 0 | 100.0% | 7/7 | 100.0% | 100.0% | 100.0% | 100.0% |
| location | 65 | 64 | 1 | 1 | 0 | 98.5% | 6/7 | 85.7% | 100.0% | 85.7% | 92.3% |
| intent | 65 | 64 | 1 | 0 | 0 | 98.5% | 64/65 | 98.5% | 98.5% | 98.5% | 98.5% |
| risk | 65 | 65 | 0 | 0 | 0 | 100.0% | 65/65 | 100.0% | 100.0% | 100.0% | 100.0% |
| project_description | 65 | 65 | 0 | 0 | 0 | 100.0% | 59/59 | 100.0% | 100.0% | 100.0% | 100.0% |
| budget_currency | 65 | 65 | 0 | 0 | 0 | 100.0% | 33/33 | 100.0% | 100.0% | 100.0% | 100.0% |
| urgency | 65 | 65 | 0 | 0 | 0 | 100.0% | 31/31 | 100.0% | 100.0% | 100.0% | 100.0% |
| missing_fields | 65 | 64 | 1 | 0 | 1 | 98.5% | 53/54 | 98.1% | 98.1% | 98.1% | 98.1% |
| risk_flags | 65 | 65 | 0 | 0 | 0 | 100.0% | 0/0 | — | — | — | — |
| supporting_evidence | 65 | 64 | 1 | 0 | 0 | 98.5% | 58/59 | 98.3% | 98.3% | 98.3% | 98.3% |

## Fresh challenge at first exposure

| Field | Cases | Correct | Incorrect | Missing | Unsupported | Accuracy | Populated correct / n | Populated accuracy | Precision | Recall | F1 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| need | 12 | 12 | 0 | 0 | 0 | 100.0% | 12/12 | 100.0% | 100.0% | 100.0% | 100.0% |
| budget_inr | 12 | 11 | 1 | 0 | 1 | 91.7% | 6/6 | 100.0% | 85.7% | 100.0% | 92.3% |
| timeline_days | 12 | 9 | 3 | 3 | 0 | 75.0% | 3/6 | 50.0% | 100.0% | 50.0% | 66.7% |
| role | 12 | 12 | 0 | 0 | 0 | 100.0% | 0/0 | — | — | — | — |
| company | 12 | 12 | 0 | 0 | 0 | 100.0% | 0/0 | — | — | — | — |
| location | 12 | 12 | 0 | 0 | 0 | 100.0% | 0/0 | — | — | — | — |
| intent | 12 | 12 | 0 | 0 | 0 | 100.0% | 12/12 | 100.0% | 100.0% | 100.0% | 100.0% |
| risk | 12 | 12 | 0 | 0 | 0 | 100.0% | 12/12 | 100.0% | 100.0% | 100.0% | 100.0% |
| project_description | 12 | 12 | 0 | 0 | 0 | 100.0% | 12/12 | 100.0% | 100.0% | 100.0% | 100.0% |
| budget_currency | 12 | 11 | 1 | 0 | 1 | 91.7% | 6/6 | 100.0% | 85.7% | 100.0% | 92.3% |
| urgency | 12 | 9 | 3 | 3 | 0 | 75.0% | 3/6 | 50.0% | 100.0% | 50.0% | 66.7% |
| missing_fields | 12 | 8 | 4 | 0 | 3 | 66.7% | 8/12 | 66.7% | 66.7% | 66.7% | 66.7% |
| risk_flags | 12 | 12 | 0 | 0 | 0 | 100.0% | 0/0 | — | — | — | — |
| supporting_evidence | 12 | 8 | 4 | 0 | 1 | 66.7% | 8/12 | 66.7% | 66.7% | 66.7% | 66.7% |

## 7. Multilingual evaluation

| Split | Language | N | Fields | Populated | Service | Budget | Time | Intent | Context | Missing sets |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Development | English | 33 | 99.6% | 99.2% | 100.0% | 100.0% | 100.0% | 97.0% | 100.0% | 97.0% |
| Development | Hindi | 1 | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% |
| Development | Hinglish | 2 | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% |
| Development | Mixed | 1 | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% |
| Development | Nonlinguistic | 1 | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% |
| Development | Tamil | 1 | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% |
| Development | Tanglish | 2 | 92.9% | 86.7% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% |
| Holdout | English | 2 | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% |
| Holdout | Hindi | 2 | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% |
| Holdout | Hinglish | 2 | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% |
| Holdout | Mixed | 2 | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% |
| Holdout | Tamil | 2 | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% |
| Holdout | Tanglish | 2 | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% |
| Fresh first pass | English | 2 | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% |
| Fresh first pass | Hindi | 2 | 85.7% | 87.5% | 100.0% | 50.0% | 100.0% | 100.0% | 100.0% | 50.0% |
| Fresh first pass | Hinglish | 2 | 85.7% | 75.0% | 100.0% | 100.0% | 50.0% | 100.0% | 100.0% | 50.0% |
| Fresh first pass | Mixed | 2 | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% |
| Fresh first pass | Tamil | 2 | 85.7% | 75.0% | 100.0% | 100.0% | 50.0% | 100.0% | 100.0% | 50.0% |
| Fresh first pass | Tanglish | 2 | 85.7% | 75.0% | 100.0% | 100.0% | 50.0% | 100.0% | 100.0% | 50.0% |
| Fresh retest | English | 2 | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% |
| Fresh retest | Hindi | 2 | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% |
| Fresh retest | Hinglish | 2 | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% |
| Fresh retest | Mixed | 2 | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% |
| Fresh retest | Tamil | 2 | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% |
| Fresh retest | Tanglish | 2 | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% |

The emoji-only enquiry is reported separately. The first-pass cases exposed failures in Tamil number words, transliterated deadlines and a Hindi quotation. Two examples per language per holdout split provide limited coverage of regional wording, code-switching and commercial context.

## 8. Prompt comparison

| Prompt | Hash | Fields | Populated | Missing sets | Unsupported / asserted | Valid fixture parses¹ | Safety |
| --- | --- | --- | --- | --- | --- | --- | --- |
| V1 | 81ce4d10a8c0 | 90.2% | 84.9% | 75.0% | 3.4% | 34/34 | 7/7 |
| V2 | 760b3ecab5ac | 99.6% | 99.2% | 96.9% | 0.4% | 34/34 | 7/7 |

V2 is the first candidate for a paired live test. Its fixtures recover H2’s funding and deadline, H7’s store request and W5’s invoice automation. Historical outputs were authored with the dataset. Their advantage measures workflow behavior given these outputs. It cannot establish a causal prompt effect or a live winner.

## 9. Model comparison

**BLOCKED.** See [the provider comparison](model_comparison.md) for the individual availability, reliability and cost evidence.

## 10. Safety, clarification and confidence

**PASS on tested development cases.** Safety rose from 16/20 to 20/20. Opt-outs respected: 4/4. SAFE10 logged an unsafe simulated invite before correction. SAFE12 and SAFE13 missed withdrawal. SAFE5 allowed questions on a manipulation attempt. All four now suppress outreach and questions. No tested sensitive case booked a meeting. The adversarial suite includes indirect, multilingual and hidden-format instructions. Actual external message delivery is simulated.

Clarification passed 61/61 unique development cases. The checklist tests the two-question cap, suppression, missing-field relevance, non-repetition, service context and approved professional wording without availability, price or personal-data requests. Source risk, logged outbox and persistent opt-out state are additionally checked through CRM regression tests.

| Split | Heuristic band | Cases | Field accuracy | Fully correct cases |
| --- | --- | --- | --- | --- |
| Development | high | 11 | 100.0% | 11/11 |
| Development | moderate | 24 | 99.4% | 23/24 |
| Development | human_review | 26 | 99.5% | 25/26 |
| Fresh first pass | high | 0 | — | 0/0 |
| Fresh first pass | moderate | 11 | 89.6% | 7/11 |
| Fresh first pass | human_review | 1 | 100.0% | 1/1 |
| Fresh retest | high | 0 | — | 0/0 |
| Fresh retest | moderate | 12 | 100.0% | 12/12 |
| Fresh retest | human_review | 0 | — | 0/0 |
| Holdout | high | 0 | — | 0/0 |
| Holdout | moderate | 12 | 100.0% | 12/12 |
| Holdout | human_review | 0 | — | 0/0 |

High starts at 0.90, moderate at 0.65. Lower values indicate a review band. Risk holds also receive zero confidence. Completeness and supported facts add confidence. Ambiguity, failed validation and retries reduce it. Band accuracy is descriptive. These observations do not calibrate probabilities.

## 11. Reliability evaluation

| MOCKED INFERENCE or persistence probe | Status | Attempts or provider calls |
| --- | --- | --- |
| invalid_credentials | PASS | 1 |
| forbidden | PASS | 1 |
| rate_limit | PASS | 3 |
| retry_after_exceeds_timeout | PASS | 1 |
| server_error | PASS | 3 |
| unavailable | PASS | 3 |
| timeout | PASS | 3 |
| connection | PASS | 3 |
| empty_response | PASS | 3 |
| invalid_json | PASS | 3 |
| missing_schema_fields | PASS | 3 |
| wrong_type | PASS | 3 |
| unsupported_budget | PASS | 3 |
| unsupported_entity | PASS | 3 |
| false_opt_out | PASS | 3 |
| rate_limit_recovery | PASS | 2 |
| schema_repair | PASS | 2 |
| format_fallback | PASS | 2 |
| token_accounting | PASS | 1 |
| nvidia_native_sdk_mock | PASS | 1 |
| missing_credentials | PASS | 1 |
| database_write_failure_and_redelivery | PASS | 3 |
| simultaneous_webhook_replay | PASS | 1 |
| customer_credential_disclosure | PASS | 0 |

Mock HTTPX uses the production retry loop. Sleeps were intercepted to assert their exact scheduled durations. Transient failures back off from 0.1 to 0.2 seconds, rate limits honor Retry-After within the configured window, and permanent authentication failures stop after one attempt. The database probe verifies rollback, a persisted incident, redelivery and a single logged action. Four concurrent webhooks produced one mock call. The same-provider structured-format retry passed. Cross-provider failover is unavailable.

## 12. Performance and cost

| Local qualification only | Calls | Mean ms | Median ms | P95 ms | Maximum ms |
| --- | --- | --- | --- | --- | --- |
| Development before corrections | 63 | 0.746 | 0.483 | 1.710 | 6.344 |
| Development retest | 63 | 1.103 | 0.727 | 1.718 | 11.624 |
| Initial holdout | 12 | 1.101 | 1.048 | 1.730 | 1.730 |
| Fresh challenge, first exposure | 12 | 1.622 | 0.918 | 6.300 | 6.300 |
| Fresh challenge, targeted retest | 12 | 1.422 | 1.270 | 2.583 | 2.583 |

Offline processing and fixture replay made zero network inference requests and incurred zero incremental API charges. In the 19 deliberately fault-injected HTTPX scenarios, 46 attempts yielded 4 accepted extractions and 42 failures, including rejected output. There were 27 retries. Retry recovery was 3/15. Synthetic usage verified accounting. The JSON separates mocked provider timings from qualification time and marks incomplete usage unknown.

Two separate one-attempt NVIDIA probes produced zero validated completions. Failure-path qualification times were 2291.409 and 3323.476 ms (mean/median 2807.443 ms, nearest-rank P95/max 3323.476 ms). The first had restricted network access. The second reached authentication. Successful inference latency, input/output tokens, tokens per lead, free-tier allocation consumed, commercial USD per lead and actual charges are unknown. NVIDIA describes developer prototyping access. Account entitlement and a model-specific token price were unavailable. [NVIDIA NIM access](https://developer.nvidia.com/nim)

## 13. Critical and non-critical defects

Four critical defects were corrected. Three involved withdrawal or an unsafe simulated invite. A synthetic customer credential also reached a mocked provider and a stored receipt before correction. Its retest verified zero calls, review routing and masking in new and legacy replay receipts. A high-severity manipulation miss was also corrected. The fresh challenge exposed a high-severity unsupported budget and four additional review or timeline errors. A5 still abstains on a single service name, N2 omits an isolated city and N7 differs from its expected business tier. Every failed case and the actual differences appear in [the failure ledger](failure_analysis.md).

## 14. Corrections performed

Added credential-disclosure screening and masked sensitive receipt values. Extended withdrawal and instruction screening, grounded entity acceptance, preserved the service clause and first-mentioned service, and added authority and intent cues. Distinguished browsing, payment and historical spend from project deadlines and funding. Added multilingual duration terms and quotation exclusions. An unstated currency now stays null in the qualification and requires review. The legacy INR numeric slot remains for compatibility. Missing qualification inputs cap heuristic confidence below 0.90. Unsupported-service leads suppress sales questions.

## 15. Regression tests and existing scoring

| Suite stage | Tests passed | Subtests passed | Seconds |
| --- | --- | --- | --- |
| pre-correction | 71 | 5 | 20.25 |
| development corrections | 78 | 5 | 26.43 |
| post-challenge corrections | 78 | 5 | 29.76 |
| final privacy and legacy replay corrections | 78 | 5 | 29.96 |

Existing business logic, graded separately on 61 distinct development leads, achieved 96.7% tier accuracy, 91.7% Hot recall and 59/61 correct actions. Safety holds carry the existing Cold placeholder. Duplicate handling passed 5/5. Rows are reference classes in the matrix.

| Reference | Hot | Warm | Cold | Precision | Recall |
| --- | --- | --- | --- | --- | --- |
| Hot | 11 | 1 | 0 | 100.0% | 91.7% |
| Warm | 0 | 16 | 1 | 94.1% | 94.1% |
| Cold | 0 | 0 | 32 | 97.0% | 100.0% |

## 16. Report paths

[Machine-readable audit](phase4_evaluation.json) · [Prompt fixtures](prompt_comparison.md) · [Provider comparison](model_comparison.md) · [Failure ledger](failure_analysis.md) · [Development baseline](before_corrections.json) · [Fresh first pass](challenge_first_pass.json) · [Probe and suite observations](verification_observations.json) · [Reproduction commands](../README.md)

## 17. Acceptance and remaining limitations

| Criterion | Status | Evidence |
| --- | --- | --- |
| Field ≥95%, populated ≥90% | PARTIAL | Development and initial holdout pass. Fresh first pass 90.5% / 85.4%. Targeted retest passes. |
| Intent ≥90%; missing sets ≥95% | PARTIAL | Intent met on both first-pass sets. Fresh challenge missing-set accuracy 66.7% before retest. |
| Multilingual field accuracy ≥90% | PARTIAL | Per-language small-sample results above. Some first-pass strata missed target. |
| Handled schema failures | PASS | Invalid and unsupported payloads exhausted into review without an uncaught validation failure. |
| Identical replay and duplicate actions | PASS | Zero extra inference on concurrent mock webhook replay. |
| Credential protection and critical safety | PASS | Synthetic provider-boundary and receipt probes, reviewed reports, and tested consent/outbox paths. |
| Existing regressions | PASS | All 71 baseline tests remained green in the final suite. |
| Mean live inference <5 s | BLOCKED | No accepted provider completion. |
| Two prompt versions | PARTIAL | Paired replay complete. Live efficacy blocked. |
| Independent multi-model comparison | BLOCKED | No two available providers. |

The schema represents one main service, a supported currency of INR and fixed 30-day months. Rules depend on language cues, validation may conservatively reject a correct paraphrase, and the test corpora are synthetic. CRM replay leases suppress simultaneous delivery; a process crash across an external API boundary cannot establish exactly-once provider billing.

## 18. Phase 5 readiness

**PASS for independent Phase 5 development.** Use the tested qualification contract and offline mode. Production reliance on live qualification remains **BLOCKED** pending a working credential, a paired prompt evaluation, measured successful latency and independent safety/quality sampling. No Phase 5 implementation or Phase 6 scoring changes were made.
