"""Application service for guardrail telemetry, consent, and error queue operations."""
import json
from collections import Counter

from app.database import repository as repo
from app.database.connection import read_transaction
from app.guardrails.consent_manager import is_opted_out, revoke_consent
from app.guardrails.input_validator import load_guardrail_policy
from app.guardrails.privacy import sanitize_audit_payload
from app.reliability.circuit_breaker import CircuitBreaker
from app.reliability.error_queue import list_errors, mark_retry, resolve_error
from app.reliability.retry_policy import load_reliability_policy


class GuardrailService:
    def __init__(self, engine) -> None:
        self.engine = engine
        self.breakers = {
            name: CircuitBreaker(name)
            for name in load_reliability_policy()["provider_fallback_order"]
        }

    def status(self) -> dict:
        policy = load_guardrail_policy()
        return {
            "status": "active",
            "policy_version": policy["version"],
            "max_message_length": policy["max_message_length"],
            "max_request_bytes": policy["max_request_bytes"],
            "communication_limits": policy["communication_limits"],
        }

    def statistics(self) -> dict:
        with read_transaction(self.engine.path) as db:
            rows = db.execute(
                "SELECT step, detail FROM audit WHERE step IN ('action', 'extraction', 'consent_revoked', 'identity_conflict')"
            ).fetchall()
            flags: Counter[str] = Counter()
            actions: Counter[str] = Counter()
            for r in rows:
                detail = json.loads(r["detail"])
                if r["step"] == "consent_revoked":
                    flags["opt_out"] += 1
                elif r["step"] == "identity_conflict":
                    flags["conflict"] += 1
                elif r["step"] == "action":
                    actions[detail.get("action", "unknown")] += 1
                elif r["step"] == "extraction":
                    dec = detail.get("final_decision") or {}
                    if dec.get("flag"):
                        flags[dec["flag"]] += 1
            opted_out = db.execute("SELECT count(*) FROM leads WHERE opted_out=1").fetchone()[0]
            pending_reviews = db.execute(
                "SELECT count(*) FROM reviews WHERE status IN ('open', 'assigned')"
            ).fetchone()[0]
            unresolved_errors = db.execute(
                "SELECT count(*) FROM errors WHERE resolved=0"
            ).fetchone()[0]
            return {
                "opted_out_leads": opted_out,
                "pending_reviews": pending_reviews,
                "unresolved_errors": unresolved_errors,
                "risk_flags": dict(flags),
                "action_counts": dict(actions),
            }

    def events(self, *, limit: int = 50, offset: int = 0) -> list[dict]:
        with read_transaction(self.engine.path) as db:
            rows = db.execute(
                """SELECT id, lead, step, at, detail FROM audit
                   WHERE step IN ('action', 'consent_revoked', 'identity_conflict', 'error_retry_requested', 'error_resolved')
                   ORDER BY id DESC LIMIT ? OFFSET ?""",
                (limit, offset),
            ).fetchall()
            return [
                {
                    "id": r["id"],
                    "lead_id": r["lead"],
                    "step": r["step"],
                    "at": r["at"],
                    "detail": sanitize_audit_payload(json.loads(r["detail"])),
                }
                for r in rows
            ]

    def reliability_status(self) -> dict:
        policy = load_reliability_policy()
        with read_transaction(self.engine.path) as db:
            unresolved = db.execute("SELECT count(*) FROM errors WHERE resolved=0").fetchone()[0]
        return {
            "policy_version": policy["version"],
            "retry": policy["retry"],
            "circuit_breakers": {k: b.snapshot() for k, b in self.breakers.items()},
            "unresolved_errors": unresolved,
        }

    def errors(
        self,
        *,
        resolved: bool | None = None,
        stage: str | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> list[dict]:
        with read_transaction(self.engine.path) as db:
            return list_errors(db, resolved=resolved, stage=stage, limit=limit, offset=offset)

    def retry_error(self, error_id: int) -> dict:
        def apply(db):
            return mark_retry(db, error_id)

        try:
            return self.engine.transact(f"error-retry:{error_id}", apply)
        except repo.NotFound as exc:
            raise KeyError(str(exc)) from None

    def resolve_error(self, error_id: int, note: str) -> dict:
        def apply(db):
            return resolve_error(db, error_id, note=note)

        try:
            return self.engine.transact(f"error-resolve:{error_id}", apply)
        except repo.NotFound as exc:
            raise KeyError(str(exc)) from None

    def get_consent(self, lead_id: int) -> dict:
        with read_transaction(self.engine.path) as db:
            row = repo.lead_row(db, lead_id)
            return {
                "lead_id": lead_id,
                "opted_out": is_opted_out(db, lead_id),
                "status": row["status"],
                "updated_at": row["updated"],
                "source": row["source"],
            }

    def opt_out(self, lead_id: int, *, source: str = "staff_api") -> dict:
        def apply(db):
            return revoke_consent(db, lead_id, source=source)

        updated = self.engine.transact(f"opt-out:{lead_id}", apply)
        return {
            "lead_id": lead_id,
            "opted_out": bool(updated["opted_out"]),
            "status": updated["status"],
            "updated_at": updated["updated"],
            "source": source,
        }
