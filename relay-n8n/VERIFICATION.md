# Verification status

The workflow JSON is a local export requiring manual import, credentials and publication. The integration test suite uses a mock n8n transport and isolated CRM. A mock response is not proof of a running n8n workflow.

For a real verification, start the configured local n8n instance, publish the workflow, then use the authenticated simulator to submit a synthetic website enquiry and an Instagram enquiry. Inspect n8n's execution list, the corresponding Relay integration history, and the CRM. Repeat the same event ID to check replay. Test a missing or invalid webhook credential and an unavailable server. No real customer messaging is required.

The NVIDIA provider should be verified separately through the application qualification endpoint. A successful n8n health response does not verify model access.
