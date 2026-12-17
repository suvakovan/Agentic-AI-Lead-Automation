# Relay n8n local runtime

See [integration setup](../docs/n8n_integration.md), [workflow](../docs/n8n_workflow.md), and [troubleshooting](../docs/n8n_troubleshooting.md). The exported workflow contains no credentials. It must be imported, authenticated and published in a local n8n instance before use.

After configuring and publishing n8n, run a synthetic event through Relay with `.\.venv\Scripts\python.exe relay-n8n\relay_n8n.py --source website`. For an Instagram payload use `--source instagram`. A live LLM setting makes a provider request and can incur charges. The script prints its event ID before sending. If the outcome is unknown, retry the identical source with `--event-id` set to that printed ID.
