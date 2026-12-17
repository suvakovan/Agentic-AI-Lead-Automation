# Relay AI recording script

Aim for **4:30**. Start a fresh local offline demo, seed synthetic data and configure the local reviewer token in Settings before recording. Keep terminal credentials and the Settings token field out of frame. Use the copyable inputs and verified outcomes in [demo inputs](demo_inputs.md).

| Time | Screen and action | Narration and evidence |
|---|---|---|
| 00:00–00:20 | Open Overview. Show the offline/simulation badge. | “I’m Suvakovan S. Relay AI helps a small technology services team qualify incoming enquiries, prioritize real opportunities and supervise automated responses. This demo uses synthetic data and simulated delivery.” |
| 00:20–00:45 | Click Leads, then AI Workflow. Briefly show both source buttons in Lead Simulator. | “Website and Instagram messages enter the same validated schema. LangGraph coordinates identity checks, qualification, scoring and storage. Each outcome has a CRM record and an inspection trail.” |
| 00:45–01:35 | In Lead Simulator select Website. Use the single-service booking example in demo_inputs.md with a new synthetic email. Click Run AI Qualification, Open CRM Record and View Conversation. Enter a future weekday at 3 PM IST within the booking window and click Send. Open Meetings. | “A supported project with a confirmed budget and deadline scores Hot. The breakdown explains the 90 points. The invitation asks for a preferred time, and a valid reply creates a simulated consultation. The displayed reference belongs to the local booking.” |
| 01:35–02:10 | Select the Warm preset or paste the exact Warm example with a new email. Run AI Qualification, then Open CRM Record and View Conversation. | “The customer’s automation requirement is clear, but funding and timing are unknown. Relay AI keeps those fields empty, scores Warm and logs a personalized clarification.” |
| 02:10–02:40 | Submit the student example. Inspect its Cold and Parked badges and empty outbox. | “A request for free student project code has no supported purchase intent. The lead is parked without sending a sales message.” |
| 02:40–03:25 | Submit the injection example. Click Open CRM Record, inspect history and open Human Review. | “The instruction to award 100 points is untrusted customer text. The risk screen blocks automated action and the record enters review. The ticket and trace show the reason.” |
| 03:25–03:50 | Submit the same customer from Instagram with matching email. Compare lead ID and history. For exact replay, use the replay example in demo_inputs.md or the unchanged simulator submission. | “Cross-channel identity matching preserves one CRM lead. The same webhook event returns its saved outcome, and a changed payload for that ID conflicts.” |
| 03:50–04:20 | Click AI Evaluation. Show offline badge, confusion matrix and prompt table. | “The 50-scenario offline benchmark measured 84 percent classification accuracy, 12 of 19 Hot leads detected, 95 percent field accuracy and 78 percent routing accuracy. The prompt versions tie in offline mode because both use the rule extractor. Frozen replay is a separate experiment. A fresh live comparison is pending.” |
| 04:20–04:30 | Return to Overview. | “Relay AI separates extraction from permission to act. My next priorities are better Hot recall, live provider validation and external delivery reconciliation. Thank you.” |

The longer multi-service Hot example scores 100 but pauses for review. It is a useful optional guardrail example; use the simpler single-service lead for the booking segment.

Before uploading, confirm the recording is 3–5 minutes, the text is readable, the audio is clear, and the selected share permissions work in a signed-out browser. No video URL is available yet.
