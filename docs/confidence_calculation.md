# Extraction confidence

This heuristic describes available evidence. It is separate from business scoring, tier and the existing decision confidence. The model cannot submit a confidence field.

1. Start at 0.35. Add 0.20 for a supported service and 0.15 for known intent. Add 0.10 each for verified budget, timeline and purchasing role.
2. Cap incomplete projects at 0.89. Browsing and nonbuyer intent start from 0.80 because purchase details usually do not apply.
3. Subtract 0.12 per distinct ambiguity, 0.02 per retry and another 0.04 per invalid output or rejected claim.
4. Clamp to 0–1 and round to two decimals. Screened and failed extractions receive zero.

For example, an explicit chatbot project with no other details yields 0.70. A verified website enquiry with an amount and deadline but unknown authority yields 0.89.

The default LLM_REVIEW_THRESHOLD is 0.65. Results below it require review. Unconfirmed currency, contradictory evidence, multiple services and other hard ambiguities require review even above it. Vague timing alone uses the confidence penalty. Opt-outs suppress communication. Existing CRM policy may impose additional holds. Replay retains legacy routing to keep historical comparisons stable.

The heuristic assumes correctly grounded facts. It is uncalibrated and cannot establish a probability of correctness or comparative language accuracy. Validate against independent labeled examples before relying on it operationally.
