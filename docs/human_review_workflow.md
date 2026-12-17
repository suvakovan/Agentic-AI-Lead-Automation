# Human review

A review-producing event commits the existing CRM review before interrupting. The interrupt node only exposes workflow ID, lead ID, reason and owner. It has no non-idempotent side effects. A server-generated thread ID connects Command(resume=...) to the same persistent execution.

Set WORKFLOW_REVIEWER_TOKEN privately in the ignored .env or server process before startup. The application stays on 127.0.0.1. Missing token configuration disables the new staff endpoints with 503. Invalid or absent authorization returns 401. The normal application factory requires this token on legacy accept and resolve operations in every mode. Only a development caller explicitly injecting a replay Engine without any configured token retains legacy fixture access. The workflow resume endpoint always requires a configured bearer token. Swagger UI exposes the WorkflowReviewer bearer scheme under Authorize.

Keep this shared local staff credential out of customer requests. All authorized staff can access synthetic workflows. Production needs per-user authentication, authorization and reviewer attribution.

| Decision | Persisted behavior |
| --- | --- |
| approve_follow_up | Assign to staff and record approval for follow-up |
| request_information | Assign to staff and record the information request |
| reject | Close as Unqualified |
| unsafe | Close as Unsafe |
| close | Close as Unqualified |

Approval and information requests intentionally remain staff-owned. They do not automatically reopen outreach after a safety hold. All decisions recheck consent. An opted-out customer stays opted out, with no new message.

The same repeated decision returns the completed state. A conflicting later decision returns 409. Invalid decisions return 422. A resume failure returns a sanitized error and can be retried with the same decision.

~~~powershell
# In a separate PowerShell client session, read the token without echo.
$reviewSecret = Read-Host 'Reviewer token' -AsSecureString
$reviewCredential = [pscredential]::new('reviewer', $reviewSecret)
$headers = @{ Authorization = 'Bearer ' + $reviewCredential.GetNetworkCredential().Password }
$workflowId = Read-Host 'Workflow UUID from webhook response'
$uri = "http://127.0.0.1:8000/api/v1/workflows/$workflowId"
Invoke-RestMethod $uri -Headers $headers
Invoke-RestMethod "$uri/history" -Headers $headers
$decision = @{ decision = 'request_information' } | ConvertTo-Json
Invoke-RestMethod "$uri/resume" -Method Post -Headers $headers -ContentType 'application/json' -Body $decision
~~~

Keep the UUID from the webhook response. To test persistence, stop and restart the server against the same database before sending the decision. Reuse the UUID after restart. The checkpoint is retained after completion.
