# Relay AI scoring rubric — v1.0.0

**Objective:** prioritize genuine technology-service purchases while preserving missing facts and human supervision. Source of truth: config/scoring_rubric_v1.json and app/scoring.

| Signal | Maximum | Award rule and business reason |
|---|---:|---|
| Service fit | 35 | Supported website, app, chatbot, automation, analytics or cloud requirement; establishes relevance |
| Confirmed budget | 25 | Confirmed INR budget at least 50,000; indicates feasible funding |
| Timeline | 15 | Explicit target within 30 days; prioritizes near-term demand |
| Purchase intent | 15 | Genuine project/quote enquiry; separates buyers from browsing or homework |
| Decision authority | 10 | Explicit authorized approver; helps sales conversion, but is optional for Hot |

**Classification:** Hot requires at least 90 points, supported project intent, confirmed qualifying budget and qualifying timeline. Genuine supported projects otherwise remain Warm (normally 50–89). Nonbuyers, unsupported needs or unclear intent are Cold; eligibility gates can override the numeric total. Warm threshold configuration is 50.

**Missing information:** null earns no points. No budget, authority or date is invented. At most two targeted clarification questions request missing commercial facts. Service fit plus intent earns 50; funding plus urgency earns 90 even without authority, protecting recall for staff researching on behalf of buyers.

**Confidence is not the sales score.** For a supported project, base confidence is 0.70 plus 0.09 for each available budget, timeline and role. Clear nonbuyer/browsing confidence starts at 0.94; unclear starts at 0.35; suspended scoring starts at zero. When extraction confidence exists, blend 50/50 and cap at extraction confidence + 0.10, then subtract 0.12 per ambiguity and clamp to 0–1. These are heuristics, not calibrated probabilities. High is at least 0.90; Moderate at least 0.65.

**Review and consent:** opt-out suppresses contact. Sensitive content, injection, identity conflict, extraction failure, any unresolved ambiguity, confidence below 0.65 or missing contact can override ordinary routing. Classification and routing remain distinct: a commercially Hot lead may require review.

| Worked facts | Arithmetic | Tier and ordinary route |
|---|---|---|
| Website; project; confirmed INR 100,000; 20 days; authority unknown | 35 + 25 + 15 + 15 + 0 = 90 | Hot → invite |
| Automation; project; funding/date/authority unknown | 35 + 0 + 0 + 15 + 0 = 50 | Warm → follow-up |
| Student seeking free source code; no supported commercial project | 0 + 0 + 0 + 0 + 0 = 0 | Cold → park |

These are worked rule inputs, not live-model performance claims. Evidence: tests/test_scoring.py, [evaluation report](evaluation_report.md). Guardrails take priority over outreach.
