# Security and publication audit

## Verified local controls

The API enforces loopback peer and host checks. Configuration uses Pydantic SecretStr and environment variables. Logs and exposed audit payloads mask contact identifiers and disclosed credentials. Incoming customer messages cannot provide scores, status or owners. Public examples use synthetic data. Database files, secrets, environments, frontend dependencies/build output, logs and private recordings are excluded by .gitignore.

The final audit fixed booking operations that lacked opt-out checks, missing-resource handling, reply event replay/conflict checks, and missing frontend ignore patterns. Cancellation remains allowed after opt-out. The scanner output is [security_scan.json](security_scan.json); it contains paths and rule names only. No discovered credential value is printed.

## Scope and limits

scripts/audit_secrets.py scans source, documentation, JSON/CSV artifacts, public logs, environment examples and frontend/dist for common key formats and private-key headers. It skips private .env, .venv, dependency trees and Git internals. It is a heuristic scan, not proof that every possible secret format is absent. The local .env was preserved; no keys were revoked or replaced.

The initial Git history contained one README-only commit. The publication check inspected that commit and the staged assessment files for credential patterns, nonblank secret settings and private artifacts. Prior failed NVIDIA authentication remains documented in the qualification report. Revoke and replace any credential that was shared or committed outside this reviewed history.

## Production blockers

- Staff access uses one bearer token and caller-selected role headers. This is demo authorization, not independently authenticated RBAC.
- The browser stores the local staff token in localStorage. Clear it after demonstration; never embed a provider key in VITE_* variables.
- SMTP and calendar adapters are unverified externally. A crash after a real send and before commit needs delivery reconciliation.
- SQLite files and customer transcripts need OS permissions, retention/deletion policy and backups for real use.
- Real Meta webhooks require verification challenges, signature validation, application permissions and account onboarding; none are claimed here.
- No penetration test, dependency vulnerability certification or production security review was performed.

Use loopback bindings, offline mode, synthetic identities and simulated delivery for the assessment demo.
