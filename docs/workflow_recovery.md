# Recovery and idempotency

The CRM is authoritative for lead history and business effects. The workflow database retains event reservations, thread IDs, attempt counts, checkpoints and node traces.

| Failure window | Recovery |
| --- | --- |
| Before qualification | Resubmit the identical webhook. Continue from the durable checkpoint |
| After provider dispatch, before checkpoint | A provider call may be repeated. Attempts are charged before dispatch and remain bounded by the event allowance |
| After qualification checkpoint | Restore validated facts without another inference |
| Before CRM commit | Roll back. Keep the graph checkpoint. Resubmit the same event |
| After CRM commit, before graph checkpoint | The stored receipt is detected and returned without duplicate actions |
| During human review | Resume the existing workflow UUID with an authorized decision |
| After review commit, before finalization | Retry the same decision. The workflow_review audit prevents applying it twice |
| After opt-out | Resume records suppression. Approval cannot restore consent |
| Exhausted provider attempts | Persist an llm error, suppress outreach and pause for human review |
| CRM unavailable | Existing bounded storage retries and DATABASE_PATH.queue fallback apply |
| Node exception | Record safe category, failed node and recovery status in the workflow trace. Return a failure response |

Retry an uncommitted event in its original execution mode. A mode mismatch or changed payload returns 409. On migration, the service checks any legacy CRM fingerprint before making the first reservation. A rejected replay cannot claim the original event ID.

If a reviewer decision is checkpointed but the CRM write failed, submit that same decision through the authenticated resume endpoint. Customer webhook replay can retrieve the receipt but cannot advance the staff decision. Repeated unexpected failures before commit update one open ingestion incident keyed by the event digest. A successful commit resolves it. After a committed receipt, the workflow trace records recovery without opening a second CRM incident.

Missing credentials and authentication failures are permanent for that execution. Graph routing never silently changes providers or falls back to the old engine.

The default allowance is three total model attempts, charged in the workflow database. Extractor owns backoff and corrective retries. The graph inspects the result and does not add a second inference retry loop. A process crash after dispatch can consume an attempt without a recorded usage result. Recovered usage and cost may be unknown. Do not infer zero billing from a missing usage record.

Exactly-once local effects are tested under replay, concurrency and crash recovery. External exactly-once delivery is not claimed. Interrupted storage can prevent either audit sink from recording an incident. A caller should retain its stable event ID and original payload until receipt confirmation.

After a clean shutdown the empty event lock files in DATABASE_PATH.workflow.sqlite.locks can be recreated. Never remove lock files from a running deployment. Do not mix workers using different locking conventions.

Stop workers before backing up the CRM and companion workflow SQLite file. Use SQLite backup APIs or copy both after a clean shutdown. Preserve any WAL files if copying an active database. Do not delete checkpoints to retry a failed event. Do not edit serialized state manually.

~~~powershell
.\.venv\Scripts\python.exe -m pytest tests/test_langgraph.py -q
.\.venv\Scripts\python.exe scripts/simulate_workflow.py --scenario crm_failure
.\.venv\Scripts\python.exe scripts/simulate_workflow.py --scenario timeout
~~~

The failure simulator uses isolated temporary databases and mock providers. Checkpoint retention is per event and bounded by the graph steps for normal execution. Long-term event retention and distributed deployment are future operational work.
