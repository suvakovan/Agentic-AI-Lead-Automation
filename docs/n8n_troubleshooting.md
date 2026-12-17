# Troubleshooting n8n

| Symptom | Check |
| --- | --- |
| Disabled | Set N8N_ENABLED=true and restart Relay |
| Server unreachable | Check the n8n process and local port 5678 |
| Webhook not found | Import and publish the workflow, then use the production webhook URL |
| 401 or 403 | Configure Header Auth on both webhook nodes with the same private secret as N8N_WEBHOOK_SECRET |
| Backend unreachable from n8n | Match both backend node URLs to the actual Relay port |
| Outcome unknown | Check the CRM and workflow history. Retry the unchanged event with the same ID |
| Staff authorization error | Configure WORKFLOW_REVIEWER_TOKEN and save it in the frontend Settings |
| Inference unavailable | Check the provider configuration separately. n8n health does not validate the LLM |

The gateway does not automatically fall back to direct execution. The user chooses direct mode explicitly.
