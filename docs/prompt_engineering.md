# Prompt engineering

Both prompt versions use the same strict Facts schema, scoring policy and recovery path. The baseline v1 asks for explicit English service terms, whole INR amounts, day counts and stated approval responsibility. V2 adds contextual service language, role evidence, informal Indian currency and time expressions, negation and contradictory claims. This broadens the instructions while local checks still constrain accepted facts. Offline rules are shared across versions. Selecting a replay version selects its existing fixture file.

English, Tamil, Hindi, Tanglish, Hinglish, mixed text and emojis pass through normalization. Local patterns cover common forms such as website venum, वेबसाइट चाहिए and இணையதளம் வேண்டும். Tests on these phrases demonstrate rule behavior only. No measured live multilingual accuracy is available.

## Conversion rules

* k and thousand multiply by 1,000. L, lac and lakh multiply by 100,000. Thus 1.5 lakhs gives 150,000. Grouped values like ₹50,000 and 1,50,000 INR are supported.
* The canonical budget_inr field carries the numeric magnitude for compatibility. Without an explicit currency or structured INR field, budget_currency remains null and unconfirmed_currency requires review. No FX conversion takes place. Foreign currency, revenue, customer counts and rejected vendor quotes do not establish project funding.
* For an explicit supported range the lower bound goes to the legacy field. Both limits appear in the extension. Contradictory amounts require clarification.
* Today means 0 days and tomorrow means 1. A week is 7 days and a month is 30. These are relative durations without calendar, timezone or business-day adjustment. Vague wording such as soon does not establish a date.

## Prompt isolation

Customer messages and form fields are serialized as untrusted user JSON separately from system instructions. Deterministic screening runs before the provider. The corrective prompt reuses the original masked input without including rejected output. No model-generated score, action or free-form question is accepted. The API exposes only version and hash metadata. See [the prompt pack](../prompts/README.md).
