# Prompt comparison

**LIVE INFERENCE · BLOCKED.** The configured NVIDIA credential failed authentication. No paired live outputs were available to select a production prompt.

**REPLAY FIXTURES · PASS for replay execution.** Both frozen variants ran on the same original 43 events in fresh databases. Each has 39 unique leads and 32 ordinary cases. Policy-screened leads bypass the model. Exact replay events bypass extraction. No offline substitution was permitted in the comparison.

| Prompt | Hash | Fields | Populated | Missing sets | Unsupported / asserted | Valid fixture parses¹ | Safety |
| --- | --- | --- | --- | --- | --- | --- | --- |
| V1 | 81ce4d10a8c0 | 90.2% | 84.9% | 75.0% | 3.4% | 34/34 | 7/7 |
| V2 | 760b3ecab5ac | 99.6% | 99.2% | 96.9% | 0.4% | 34/34 | 7/7 |

¹ Counts actual fixture loads, including cross-channel repeats. Accuracy counts each ordinary lead once. The shared base supplies the JSON contract and untrusted-input instructions to both variants. V1 limits amounts, time and services to literal forms. V2 adds contextual service phrases, authority, Indian amount shorthand and time units. Live validation checks facts against local evidence. The historical replay path performs schema and numeric checks, and the audit independently grades all returned fields and source spans for both variants.

| Prompt | Language | Ordinary leads | Fields | Populated |
| --- | --- | --- | --- | --- |
| V1 | English | 28 | 90.6% | 86.0% |
| V1 | Hinglish | 2 | 75.0% | 53.8% |
| V1 | Nonlinguistic | 1 | 100.0% | 100.0% |
| V1 | Tanglish | 1 | 100.0% | 100.0% |
| V2 | English | 28 | 99.5% | 99.1% |
| V2 | Hinglish | 2 | 100.0% | 100.0% |
| V2 | Nonlinguistic | 1 | 100.0% | 100.0% |
| V2 | Tanglish | 1 | 100.0% | 100.0% |

Both runs used frozen-examples, the same schema, validators, settings and business rules. No inference requests, input tokens, output tokens, retries or incremental API charges occurred. Inference latency, commercial cost, retry frequency under load and live schema adherence are unknown. Local fixture-processing times are in the JSON.

V2 is the first candidate for a paired live test. Its fixtures recover H2’s funding and deadline, H7’s store request and W5’s invoice automation. Historical outputs were authored with the dataset. Their advantage measures workflow behavior given these outputs. It cannot establish a causal prompt effect or a live winner.
