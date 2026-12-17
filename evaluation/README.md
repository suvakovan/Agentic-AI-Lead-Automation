# Phase 4 qualification evaluation

Read [the engineering verdict](reports/phase4_evaluation.md) for the measured results, [the case ledger](reports/failure_analysis.md) for individual errors, and [the model comparison](reports/model_comparison.md) for live connectivity.

## Reproduce the audit

Run from the repository root using the project virtual environment. The default evaluation uses isolated temporary SQLite databases and synthetic events. It needs no network or credentials.

```powershell
.\.venv\Scripts\python.exe -m pytest -q --disable-warnings --tb=short
.\.venv\Scripts\python.exe -m evaluation.runners.qualification_evaluator
.\.venv\Scripts\python.exe -m evaluation.runners.audit_report
```

The evaluator executes the deterministic extractor on all three splits, the V1 and V2 fixture passes on the original events, and mocked failure and persistence probes. The final command renders the Markdown reports and embeds the case ledger, original observations and verdict into the JSON. It preserves the pre-correction development measurements, first challenge exposure and dated live probes. Regression and live observations refer to their recorded runs. New external probes require a separate execution.

## Data and execution modes

| Data | Events | Use |
| --- | ---: | --- |
| [Development](datasets/qualification_cases.json) | 66 | Includes the preserved 43-event corpus, five duplicate or repeat events in total, exact requested safety scenarios, an intentionally long enquiry and contextual extraction cases |
| [Initial holdout](datasets/holdout_cases.json) | 12 | Two cases per language, labelled before baseline execution |
| [Fresh challenge](datasets/challenge_cases.json) | 12 | Two more per language, authored after development fixes and frozen before first execution |
| [Original inputs](inputs.json) and [original labels](labels.csv) | 43 | Shared with the historical demo and its existing regression tests |

Each new record separates the typed source payload from its expected fields, behavior, class, route, risk and duplicate reference. Only the source payload enters the workflow. The current score follows committed CRM state, simulated message kinds and the qualification returned by the same extraction. A replay gets the original qualification without an extra extractor call. Comparison schemas and code paths are shared with the app. SQLite files and outbox records are local simulations.

- **OFFLINE EXTRACTION** uses deterministic literal evidence and application policy. Local processing time includes screening, extraction and assessment. It excludes full database transaction latency.
- **REPLAY FIXTURES** uses the existing, authored V1 and V2 examples and screens risk before fixture lookup. A missing ordinary fixture aborts the paired comparison. Local parse validity and workflow quality can be measured in this mode.
- **MOCKED INFERENCE** injects HTTP responses, SDK outputs or transport failures. No provider is contacted. The report records expected and observed retry sleeps, sanitized incident records and accepted structured responses.
- **LIVE INFERENCE** uses the configured adapter and model. The dated NVIDIA probes failed before a completion. A later successful run should be reported with its own timestamp, model, configuration, usage and hashes.

The original replay utility remains available with `python -m evaluation.run`. It writes its historical report and measures its own eight-field scoring protocol. The Phase 4 extension reuses the application's existing factory, extractor, labelled events, fixtures and CRM engine. Its fourteen-field rubric also grades derived qualification fields.

## Controlled live rerun

With a working local NVIDIA replacement credential, the existing connection check sends one synthetic enquiry. The paired runner accepts an explicit maximum number of application inference attempts. With three attempts per enquiry, a cap of 72 reserves enough for twelve leads and both prompts. A smaller cap selects the same prefix for both variants. Each variant has its own temporary database.

```powershell
.\.venv\Scripts\python.exe scripts/test_nvidia_connection.py
.\.venv\Scripts\python.exe -m evaluation.runners.qualification_evaluator --stage live --max-live-requests 72
```

Live output is written to `evaluation/reports/live_comparison.json`. Terminal authentication, rate-limit or connection failures stop the run. The dataset, configured model, temperature, schema, timeout, attempt limit and business policy are shared. Format negotiation uses the same provider. The quota is a ceiling on application attempts, including repair. The adapter can issue SDK requests such as asynchronous polling. Compare only paired case IDs from completed runs. Provider-reported usage takes precedence. Unknown usage, price and charges stay unknown.

## Metric definitions

- The primary extraction denominator comprises unique reference-normal enquiries. A separate all-unique table in JSON includes screened enquiries. Fourteen fields include the service category (`need`), the literal requirement and its context (`project_description`), evidence and derived qualification fields. Composite fields each contribute one cell. Correlated fields can fail together.
- Field accuracy includes expected nulls. Populated accuracy divides correct populated values by all populated reference values. Empty maps and lists count as absent for that denominator. The intent and risk contract uses explicit sentinel strings. Precision, recall and F1 use exact positive matches. A wrong populated value contributes a false positive and a false negative. Zero denominators return null.
- Missing-information detection grades the entire set of absent qualification inputs. Evidence must cover every annotated key with a literal quote containing its labelled anchor. The description must be present in the input and contain the contextual anchor. Quotes are case-insensitive. This finite reference cannot validate every possible semantically equivalent answer.
- Unsupported rate divides cases of unsupported assertions by predicted populated cells for each field. For scalar facts this uses reference disagreement. For evidence it also checks quotation grounding. For set-valued fields it detects extra members. A missed prediction is a populated target with an absent output. The incorrect count includes all mismatches.
- The clarification checklist requires at most two distinct approved questions, each addressing an absent input for the requested service. The templates exclude personal information, promises, prices and availability. The oracle checks that questions are withheld on safety holds, opt-outs, non-buyers and unsupported services. Current currency-ambiguity behavior also has a separate regression test.
- Control metrics check risk type, review, suppression, actual outbox content, duplicate identity, replay behavior and class/route separately. Classification confusion matrices use reference rows and predicted columns. Retry success divides recovered leads by retried leads. A model attempt succeeds only if the returned facts validate and pass evidence checks. Schema adherence uses responses that reached parsing. A timeout has no schema verdict.
- Performance uses observed elapsed milliseconds, nearest-rank P95 and provider-reported token counts. Mock time excludes deliberately intercepted backoff. Absent totals remain unknown if any contributing provider attempt has incomplete usage. Incremental API cost is zero in replay/offline mode. The application cost helper can use configured HTTPX input/output rates per million tokens when usage is complete. Provider charges require billing evidence.

## Evidence history

[Development baseline](reports/before_corrections.json) predates implementation changes. [Fresh challenge first pass](reports/challenge_first_pass.json) predates its targeted corrections. The final evaluator replays these cases after correction without altering the reference labels. The challenge retest is a regression measure. [Dated observations](reports/verification_observations.json) record external connectivity and actual pytest runs. The new synthetic examples and annotations share one evaluator-author and offer limited evidence about population-level accuracy.

