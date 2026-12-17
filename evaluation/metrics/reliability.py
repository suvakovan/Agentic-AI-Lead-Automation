"""Isolated fault-injection reliability evaluation suite."""
import sqlite3
import time
from pathlib import Path
from tempfile import TemporaryDirectory

from app.config import Settings
from app.engine import Engine, Offline
from app.extract import Extractor
from app.reliability.circuit_breaker import CircuitBreaker
from app.reliability.retry_policy import RetryPolicy
from app.schema import Website


def run_reliability_suite() -> dict:
    checks: list[dict] = []

    def add(name: str, passed: bool, detail: str) -> None:
        checks.append({"test": name, "passed": passed, "detail": detail})

    # 1. Retry policy: timeout/429/5xx retried up to max_attempts; auth failure not retried
    rp = RetryPolicy.from_config()
    add("llm_timeout_retry", rp.should_retry("timeout", 1) and not rp.should_retry("timeout", rp.max_attempts), "Bounded at max_attempts")
    add("rate_limit_429_retry", rp.should_retry("rate_limited", 1), "429 retried with backoff")
    add("auth_fail_no_retry", not rp.should_retry("authentication_failed", 1), "Permanent auth failure not retried")

    # 2. Circuit breaker activation & recovery
    cb = CircuitBreaker("nvidia", failure_threshold=2, recovery_timeout_seconds=0.02)
    cb.record_failure()
    cb.record_failure()
    opened = cb.state == "OPEN" and not cb.allow_request()
    time.sleep(0.03)
    recovered = cb.state == "HALF_OPEN" and cb.allow_request()
    cb.record_success()
    add("circuit_breaker_lifecycle", opened and recovered and cb.state == "CLOSED", "CLOSED->OPEN->HALF_OPEN->CLOSED")

    # 3. CRM write failure & fallback queue
    with TemporaryDirectory() as tmp:
        db_path = Path(tmp) / "crm_fail.db"
        def fail_write():
            raise sqlite3.OperationalError("database is locked")
        eng = Engine(db_path, Extractor(mode="offline", settings=Settings()), write_hook=fail_write, max_attempts=1)
        raised_offline = False
        try:
            eng.ingest(Website(submission_id="rel-1", form={"email": "rel1@example.test", "message": "Need website"}))
        except Offline:
            raised_offline = True
        add("crm_write_failure_fallback", raised_offline and Path(str(db_path) + ".queue").exists(), "Offline raised and .queue written")

    # 4. Delivery failure -> error queue + Review
    with TemporaryDirectory() as tmp:
        db_path = Path(tmp) / "deliv.db"
        def fail_send():
            raise OSError("Simulated outage")
        eng = Engine(db_path, Extractor(mode="offline", settings=Settings()), send_hook=fail_send, max_attempts=1)
        rec = eng.ingest(Website(submission_id="rel-2", form={"email": "rel2@example.test", "message": "Need website in 10 days. Budget INR 100000."}))
        from app.schemas.crm import ErrorQuery
        errs, total = eng.crm.errors(ErrorQuery())
        add("delivery_failure_error_queue", rec["status"] == "Review" and total == 1, "Queued in errors table and routed to Review")

        # 5. Restart & duplicate replay recovery
        restarted = Engine(db_path, Extractor(mode="offline", settings=Settings()))
        replay = restarted.ingest(Website(submission_id="rel-2", form={"email": "rel2@example.test", "message": "Need website in 10 days. Budget INR 100000."}))
        add("restart_replay_idempotency", replay["duplicate"] == "replay" and restarted.crm.errors(ErrorQuery())[1] == 1, "Zero duplicate errors/sends after restart")

    passed = sum(c["passed"] for c in checks)
    return {
        "total_checks": len(checks),
        "passed": passed,
        "failed": len(checks) - passed,
        "pass_rate": round(passed / len(checks), 4) if checks else 0.0,
        "checks": checks,
    }
