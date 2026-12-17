# Model comparison

**BLOCKED.** No provider produced a validated live completion.

| Provider | Configured model | Implementation | Result |
| --- | --- | --- | --- |
| NVIDIA | nvidia/nemotron-3.5-super-vl-120b-a12b | NVIDIA SDK with native JSON Schema | BLOCKED · authentication_failed |
| Gemini | — | No adapter or configured credential | NOT TESTED |
| Groq | — | SDK dependency and key setting only | NOT TESTED |

The generic HTTPX adapter is separately selectable. Its configured model setting is openai/gpt-oss-20b. No request was attributed to that model or to Groq. Automatic failover to another provider is absent. Retrying an unsupported response format uses the same provider.

The externally authorized NVIDIA probe used V2, temperature 0.1, a 1,024-token cap, one attempt and a 30-second timeout. It failed in 3,323.476 ms. The separate restricted-network probe failed in 2,291.409 ms. Successful inference latency, quality, usage, schema adherence, price per lead and actual charges remain unknown. No provider was substituted and no paired model ranking is available.
