# n8n integration verification

The integration is under development verification. The workflow export is in relay-n8n/workflows/relay-ai.json. JSON syntax was checked locally. Import, publication, credentials and actual execution must be confirmed in n8n before describing this as a working end-to-end integration.

The gateway tests use an in-process mock transport and real isolated Relay CRM operations. They cover reviewer authentication, event forwarding, duplicate processing, timeout and unknown outcomes, malformed responses, and untrusted destination rejection. They do not represent a live n8n server. The frontend build and component tests check the React integration.

The seven outcome branches also passed a local Node check using synthetic receipts. This executes the routing code outside n8n and does not establish node compatibility or publication.

The workspace's selected provider was Groq in live mode when inspected. A separate one-attempt synthetic NVIDIA qualification reached the provider and returned authentication_failed. Do not describe NVIDIA inference as verified until the configured credential succeeds.

The gateway stores a hashed event reference and sanitized execution metadata in a companion SQLite database. It does not store an n8n execution ID unless one can be independently verified. The workflow does not send messages or create bookings.

A headless Chrome check verified navigation to the Automation page and the n8n selector. It did not run a live n8n workflow. Known gaps include real n8n import and publication verification, workflow-specific health verification, streaming progress and detailed n8n execution views. A timeout retains OUTCOME_UNKNOWN and requires a retry with the same event ID. Workflow credentials are configured manually in n8n and are never exported in the JSON.

The full backend regression run passed 171 tests and 88 subtests after isolating a legacy test from the user's local reviewer token. A subsequent focused n8n and webhook run passed 37 tests. Frontend production builds and five component tests passed. A separate browser check verified that an unchanged submission reuses its event ID. A launcher check on temporary ports and an isolated database verified that the backend and frontend remain usable when n8n fails to start.

Node 24.14.0 meets n8n 2.50.15's declared Node requirement. An n8n version command returned 2.50.15 while npm was still installing, but the runtime failed to start because n8n-nodes-base was not yet present. Therefore that version output is not evidence of a completed installation. The original npm install stalled, and a second attempt using cached packages also made no logged progress for roughly 15 minutes. Both attempts were stopped. Docker was present but its engine was unavailable. The isolated node_modules directory can contain incomplete files. Import and end-to-end verification remain blocked until installation succeeds.

The launcher check used temporary ports 18082 and 15173 and verified the frontend proxy reached the selected backend. It explicitly reported n8n unavailable and passed the direct-mode checks.
