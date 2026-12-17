# Relay lead automation architecture

**Decision.** Run one FastAPI application with a local SQLite CRM, one hosted language model for qualification and a Python state machine for business decisions. The central demo follows one buyer from an incomplete enquiry to a consultation request, even when they change channels.

**Current baseline.** The API, database, rules, offline examples, model adapter and evaluation harness exist. The 18 local tests exercise simulated inputs and failures. The dashboard, live Groq verification and measured comparison of two prompts remain open. The design below distinguishes these tasks from the working baseline.

## Technology choices

| Component | Choice | Reason |
|---|---|---|
| Runtime and API | Python 3.12, FastAPI, Uvicorn | Both webhook formats and the reviewer interface share one process. Typed endpoints double as interactive API documentation. |
| Qualification | Groq-hosted `openai/gpt-oss-20b` via HTTPX | Hosted inference works without a local GPU. The same model can run both prompt versions. The provider remains configurable. |
| Validation | Pydantic v2 and versioned JSON Schema | Reject extra keys and incorrect types. Check that the original message supports each extracted amount and deadline. |
| Workflow | Python state machine | Code defines legal transitions, retry limits, consent checks and outbound actions. A reviewer can follow every branch in a test. |
| CRM and tracing | SQLite, Python sqlite3 and a simulated outbox | A reviewer can recreate the database locally. Unique keys protect against duplicate deliveries and an audit trail records what happened. |
| Dashboard | HTML, CSS and browser JavaScript served by FastAPI | No separate build server. One page can show incoming data, score evidence and the review queue. |
| Verification | unittest, FastAPI TestClient, HTTPX MockTransport and a Python evaluation script | Isolate failures in tests, then evaluate live extraction separately. Store reproducible results in JSON and Markdown. |
| Delivery | Git, GitHub, Mermaid and a screen recording | Publish source, setup instructions, design choices, reports, diagrams and the walkthrough link. Keep credentials and local CRM files private. |

The [Groq model page](https://console.groq.com/docs/model/openai/gpt-oss-20b) lists JSON object and JSON Schema support. The current adapter requests JSON object mode and validates the result locally. If moving to [strict structured outputs](https://console.groq.com/docs/structured-outputs), first test the exported schema with nullable fields. Keep evidence checks under either mode.

## Workflow and ownership

```mermaid
flowchart TD
    I[Instagram message] --> N[Normalise and match identity]
    W[Website form] --> N
    N --> D{Event and safety checks}
    D -->|Repeat| X[Return saved result]
    D -->|Opt out| O[Suppress contact]
    D -->|Sensitive or conflicting| H[Human review]
    D -->|Eligible| Q[Extract and validate facts]
    Q -->|Valid| S[Store facts and calculate score]
    Q -->|Retries exhausted| E[Error queue]
    S -->|CRM unavailable| E
    S --> R{Allowed action}
    R -->|Uncertain| H
    R -->|Hot| B[Request a meeting time]
    R -->|Warm| F[Ask for missing details]
    R -->|Cold| P[Park lead]
    F -->|Reply| N
    B --> L[Log approved message]
    F --> L
    L -->|Delivery failed| E
    E --> H
```

- **Capture.** Accept an Instagram message ID and sender or a website submission ID and form. Extract literal contact identifiers separately. Treat all message text as untrusted input.
- **Identity.** Match a normalised email or mobile across sources. A name alone is insufficient. Return the saved result for the same source and event ID. Reject a changed payload under that ID. Route conflicting identities to review.
- **Qualify.** Send redacted text to the model. Extract service, budget in INR, deadline in days, authority, company, location, intent and risk. Unknown values stay null. Do not give the model database or messaging tools.
- **Act.** Use approved templates. Ask up to two useful questions in one Warm message. Accept a reply on either channel and rescore using compatible evidence. Keep the conservative tier if the buyer stays silent.
- **Review.** Give a reviewer the reason, known facts, missing fields and activity history. Accept the case, suppress automated follow-ups and record a human outcome. Use outcomes for later rubric review.

## Explainable scoring

These are proposed business assumptions for a small technology services team. Validate them against the labelled examples before finalising the one-page rubric.

| Signal | Points | Evidence |
|---|---:|---|
| Service fit | 35 | Supported work such as a website, app or automation |
| Project intent | 15 | A genuine request to deliver a service |
| Budget | 25 | At least ₹50,000 available for this project |
| Urgency | 15 | Explicit deadline within 30 days |
| Authority | 10 | A person able to approve the purchase |

A supported project with sufficient budget and urgency is **Hot** at 90 or 100 points. Requiring authority would lose promising enquiries from staff researching for a buyer. A supported project missing funding or urgency stays **Warm**, even if it scores 85. Browsing, spam and unsupported work are **Cold**. Store the reason and signals with the tier.

**Permission to contact is a separate decision.** Opt-out overrides every score. Complaints, legal threats, abuse, requests for a person, suspected prompt manipulation, conflicting identities, missing contact and confidence below 0.65 block automated outreach. The initial confidence score is a measure of available evidence. Test it against observed errors before interpreting it as a probability.

**Booking.** Ask for a date, time and time zone. Accept a future, timezone-aware reply and record a Google Meet request pending confirmation. Show this state in the demo. Only a verified calendar result could justify promising availability or issuing a real meeting link.

## First end-to-end test

| Event | Expected proof |
|---|---|
| Instagram DM from a synthetic buyer asks for a website. The payload includes a contact email. | One Warm lead and one follow-up asking for budget and timing. |
| A website reply from the same email says “We have ₹80,000 and need it in 14 days.” | Same CRM ID, website need retained, score rises to 90, one invitation logged. |
| The website webhook repeats with the same ID. | No extra lead, model request or logged invitation. |
| The buyer suggests a future time with a UTC offset. | One acknowledgement, the proposed time saved and status set to Time requested. |
| The buyer opts out. | Automated contact is disabled across channels. |
| The buyer sends another project enquiry. | The CRM stays opted out. No further automated message appears. |

**Offline check.** The rule-based parser and actual CRM produced one lead, a 50-to-90 point change and three logged messages. The replay added zero messages and the final enquiry stayed suppressed. Repeat this check with the live model to verify the interpretation of the short reply. Also run separate Cold and adversarial examples for the required video.

## Data, failure handling and interface

- **Storage.** Use `leads` for current facts and owner, `aliases` for identity matches, `events` for replay protection, `audit` for the trace, `outbox` for messages and `errors` for unresolved failures.
- **Recovery.** Allow up to three attempts for transient errors. Repair malformed output, then send persistent extraction or delivery failures to review. On a failed CRM write, return a retryable error and log a masked reference outside SQLite so the source can retry the original event.
- **Delivery.** Simulate sends through the outbox. Enforce one send per template and a maximum of three automated messages per lead. Recheck consent before delivery. Keep a real messaging integration out of the demo.
- **Privacy.** Use synthetic data only. Keep credentials in server environment variables. Log masked input evidence, prompt version, model, validated facts, decision, action and attempt count. The draft records an input hash. Add an inspectable redacted summary for the walkthrough.
- **Concurrency.** Run the local demo with one worker. The draft holds a SQLite write transaction during extraction. Before accepting concurrent production traffic, reserve the event first, call the model outside the lock, then recheck identity and consent in a short transaction.
- **Interface.** Build an enquiry simulator, a lead list with review actions, and an evaluation view. Label replay and live runs clearly. Display the actual database state after each action. The current evaluation API reads the replay file, so add a separate live result selector before presenting live figures.

## Verification and delivery order

1. **Verify the model first.** Set `RELAY_ENDPOINT` to the [Groq chat endpoint](https://console.groq.com/docs/api-reference) at `https://api.groq.com/openai/v1/chat/completions`, `RELAY_MODEL` to `openai/gpt-oss-20b` and `RELAY_API_KEY` to a server-side secret. Use `RELAY_MODE=live` for the app. The draft reads exported environment variables. Run a synthetic enquiry and inspect validated facts, retry count and usage before running a batch.
2. **Prove the workflow.** Run `python -m unittest discover -v` and exercise the six-event example. Check model timeouts, bad JSON, CRM failure, delivery failure, complaints, opt-out and prompt manipulation. Investigate any duplicate message or unsafe send before releasing.
3. **Compare fairly.** Run `python -m evaluation.run --live` on both prompts with the same model and scoring rules. Each version gets a fresh database. The 43 submissions represent 39 distinct people and four repeat events. Score each person once and grade duplicate handling separately. Keep labels outside the prompt. Reserve fresh unseen examples for a final check.
4. **Report honestly.** Compare Hot recall first, then precision, class confusion, extraction, routing, deduplication, mean and p95 latency and cost per lead. Include every failure and any corrective change. If token prices or counts are missing, mark cost unknown. Keep the offline regression run from `python -m evaluation.run` separate from live evidence.
5. **Package the assessment.** Review the generated live files for sensitive content and copy a sanitised report and JSON into the public docs. The draft ignores live outputs in Git. Include setup, assumptions, workflow, prompts, rubric, product requirements, reflection and the AI assistance disclosure. Record Hot, Warm, Cold and adversarial cases in 3–5 minutes. Verify public links from a signed-out browser.
