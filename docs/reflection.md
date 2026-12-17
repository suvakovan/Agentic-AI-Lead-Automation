# Project reflection

Candidate review required: this is an AI-assisted draft based on repository evidence. Suvakovan S should personalize observations without claiming experiments that were not performed.

Relay AI illustrates why a lead-automation system needs more than an extraction prompt. Structured output creates a useful boundary, but valid JSON can still contain unsupported facts. The implementation therefore combines evidence checks with deterministic scoring, consent enforcement and human review. Separating commercial classification from action permission also allows a Hot lead to pause when its enquiry remains ambiguous.

The audit found practical integration issues: conversation views did not automatically receive captured leads, and an evaluation counter treated a legitimate clarification followed by an invitation as duplicate messaging. Fixing these boundaries was more useful than adding another model call.

Offline evaluation is repeatable and inexpensive, but it cannot establish live Nemotron accuracy, provider latency or inference cost. The synthetic benchmark exposes missed Hot leads and imperfect routing; its labels still need independent human review. Frozen prompt fixtures demonstrate downstream behavior, not a causal improvement from a new prompt. Additional inference attempts may improve extraction, but increase latency and cost, so retry budgets remain bounded.

SQLite makes the assessment easy to run and supports transactional local recovery. Higher concurrency and external delivery would require a stronger queue, reconciliation and deployment architecture. Real customer communication also introduces consent, unclear language and provider failures that synthetic examples cannot fully represent.

With more time, the priorities are fresh live evaluation, adjudicated multilingual cases, calibrated confidence and production authentication. Human supervision remains a deliberate product boundary.
