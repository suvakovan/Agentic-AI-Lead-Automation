"""Local n8n transport for existing ingestion, with a separate execution audit."""
import hashlib
import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from time import perf_counter
from urllib.parse import urlsplit
from uuid import UUID, uuid4

import httpx
from fastapi import APIRouter, Depends, HTTPException, Request
from starlette.concurrency import run_in_threadpool
from pydantic import BaseModel, ConfigDict, Field

from app.api.workflows import reviewer_access
from app.config import Settings
from app.engine import Engine, Offline
from app.schema import Instagram, Website


class Receipt(BaseModel):
    model_config = ConfigDict(extra="ignore")
    lead_id: int = Field(gt=0)
    event_id: str
    source: str
    workflow_id: str
    workflow_status: str
    correlation_id: str
    score: str
    status: str
    next_action: str
    is_duplicate: bool


class GatewayReceipt(Receipt):
    integration_id: str


def target(settings: Settings) -> str:
    try:
        parts = urlsplit(settings.n8n_base_url)
        valid = (parts.scheme == "http" and parts.hostname in ("127.0.0.1", "localhost", "::1")
                 and not parts.username and not parts.password and parts.path in ("", "/")
                 and not parts.query and not parts.fragment and bool(parts.port))
    except ValueError:
        valid = False
    if not valid:
        raise HTTPException(503, "n8n URL must be an explicit local HTTP address.")
    return settings.n8n_base_url.rstrip("/")


def router(engine: Engine, settings: Settings, transport=None) -> APIRouter:
    api = APIRouter(prefix="/api/v1/integrations/n8n", tags=["n8n"],
                    dependencies=[Depends(reviewer_access(settings))])
    db_path = engine.path + ".n8n.sqlite"

    def connection():
        db = sqlite3.connect(db_path, timeout=10)
        db.row_factory = sqlite3.Row
        return db

    with closing(connection()) as db, db:
        db.execute("""CREATE TABLE IF NOT EXISTS integration_runs(
            id TEXT PRIMARY KEY, source TEXT NOT NULL, event_hash TEXT NOT NULL,
            status TEXT NOT NULL, correlation_id TEXT, workflow_id TEXT, lead_id INTEGER,
            classification TEXT, action TEXT, error_category TEXT, http_status INTEGER,
            started_at TEXT NOT NULL, completed_at TEXT, duration_ms REAL)""")

    @api.get("/status")
    async def status():
        with closing(connection()) as db:
            counts = {row["status"]: row["count"] for row in db.execute(
                "SELECT status, count(*) AS count FROM integration_runs GROUP BY status")}
            last = db.execute(
                "SELECT completed_at FROM integration_runs WHERE status IN ('COMPLETED','DUPLICATE','HANDOVER') ORDER BY rowid DESC LIMIT 1"
            ).fetchone()
        summary = {"total_executions": sum(counts.values()),
                   "successful_executions": sum(counts.get(s, 0) for s in ("COMPLETED", "DUPLICATE", "HANDOVER")),
                   "failed_executions": counts.get("FAILED", 0),
                   "unknown_executions": counts.get("OUTCOME_UNKNOWN", 0),
                   "last_successful_execution": last["completed_at"] if last else None,
                   "backend_connected": True, "live_inference_verified": None}
        if not settings.n8n_enabled:
            return {"enabled": False, "reachable": None, "workflow_verified": None, **summary}
        url = target(settings)
        try:
            async with httpx.AsyncClient(timeout=3, trust_env=False, transport=transport) as client:
                response = await client.get(url + "/healthz", follow_redirects=False)
            reachable = response.status_code == 200
        except httpx.HTTPError:
            reachable = False
        return {"enabled": True, "reachable": reachable, "workflow_verified": None,
                "editor_url": url, **summary}

    @api.get("/executions")
    def executions():
        with closing(connection()) as db:
            return [dict(r) for r in db.execute(
                "SELECT * FROM integration_runs ORDER BY rowid DESC LIMIT 100")]

    @api.get("/config")
    def config():
        return {"enabled": settings.n8n_enabled,
                "connect_timeout_seconds": settings.n8n_connect_timeout_seconds,
                "read_timeout_seconds": settings.n8n_read_timeout_seconds,
                "webhook_auth_configured": bool(settings.n8n_webhook_secret.get_secret_value().strip()),
                "llm_mode": engine.extractor.mode, "delivery_mode": settings.delivery_mode}

    @api.get("/metrics")
    def metrics():
        with closing(connection()) as db:
            rows = db.execute("SELECT status, count(*) AS count FROM integration_runs GROUP BY status").fetchall()
            return {"counts": {r["status"]: r["count"] for r in rows},
                    "total_executions": sum(r["count"] for r in rows)}

    @api.get("/executions/{execution_id}")
    def execution(execution_id: str):
        with closing(connection()) as db:
            row = db.execute("SELECT * FROM integration_runs WHERE id=?", (execution_id,)).fetchone()
        if row is None:
            raise HTTPException(404, "Integration execution not found.")
        return dict(row)

    @api.post("/test")
    async def test_connection():
        return await status()

    async def submit(source: str, item: Instagram | Website, request: Request):
        if not settings.n8n_enabled:
            raise HTTPException(503, "n8n is disabled. Select Direct API or configure n8n.")
        if not settings.n8n_webhook_secret.get_secret_value().strip():
            raise HTTPException(503, "n8n webhook authentication is not configured.")
        url = target(settings) + "/webhook/relay-ai/" + source
        event_id = item.mid if source == "instagram" else item.submission_id
        run_id = str(uuid4())
        started = datetime.now(timezone.utc).isoformat()
        tick = perf_counter()
        with closing(connection()) as db, db:
            db.execute("INSERT INTO integration_runs(id,source,event_hash,status,started_at) VALUES(?,?,?,?,?)",
                       (run_id, source, hashlib.sha256(event_id.encode()).hexdigest(), "PROCESSING", started))
        state, category, code, receipt = "FAILED", None, None, None
        try:
            headers = {"X-Relay-Correlation-ID": str(request.state.correlation_id)}
            secret = settings.n8n_webhook_secret.get_secret_value()
            if secret:
                headers["X-Relay-Webhook-Secret"] = secret
            timeout = httpx.Timeout(settings.n8n_read_timeout_seconds, connect=settings.n8n_connect_timeout_seconds)
            async with httpx.AsyncClient(timeout=timeout, trust_env=False, transport=transport,
                                         follow_redirects=False) as client:
                response = await client.post(url, json=item.model_dump(mode="json", exclude_none=True), headers=headers)
            code = response.status_code
            if code != 200:
                category = "n8n_http_error"
                state = "OUTCOME_UNKNOWN" if code >= 500 else "FAILED"
                if code in (401, 403):
                    raise HTTPException(502, "n8n webhook rejected its configured credential.")
                raise HTTPException(503 if code >= 500 else code, "n8n request failed. Retry the same event ID.")
            try:
                candidate = Receipt.model_validate(response.json())
                if candidate.event_id != event_id or candidate.source != source:
                    raise ValueError("Mismatched receipt")
                if UUID(candidate.correlation_id) != request.state.correlation_id:
                    raise ValueError("Mismatched correlation")
                stored = await run_in_threadpool(engine.workflows.store.lookup, candidate.workflow_id)
                expected_event = hashlib.sha256((source + ":" + event_id).encode()).hexdigest()
                if stored["event"] != expected_event:
                    raise ValueError("Mismatched workflow")
                current = await run_in_threadpool(engine.workflows.status, candidate.workflow_id)
                if current["lead_id"] != candidate.lead_id:
                    raise ValueError("Mismatched lead")
                if (current.get("score") or {}).get("tier") != candidate.score:
                    raise ValueError("Mismatched classification")
                receipt = candidate
            except (ValueError, TypeError, KeyError):
                state, category = "OUTCOME_UNKNOWN", "invalid_receipt"
                receipt = None
                raise HTTPException(502, "Invalid n8n receipt. Retry the same event ID.") from None
            except (sqlite3.Error, Offline):
                state, category = "OUTCOME_UNKNOWN", "verification_unavailable"
                raise HTTPException(503, "Receipt could not be verified. Retry the same event ID.") from None
            state = "DUPLICATE" if receipt.is_duplicate else (
                "HANDOVER" if receipt.workflow_status == "pending_review" else "COMPLETED")
        except httpx.ConnectError:
            category = "connection_failed"
            raise HTTPException(503, "n8n is unreachable. Check the service or select Direct API.") from None
        except httpx.HTTPError:
            state, category = "OUTCOME_UNKNOWN", "transport_error"
            raise HTTPException(504, "Outcome unknown. Retry only with the same event ID.") from None
        finally:
            with closing(connection()) as db, db:
                db.execute("""UPDATE integration_runs SET status=?,correlation_id=?,workflow_id=?,lead_id=?,
                    classification=?,action=?,error_category=?,http_status=?,completed_at=?,duration_ms=? WHERE id=?""",
                    (state, receipt.correlation_id if receipt else str(request.state.correlation_id),
                     receipt.workflow_id if receipt else None, receipt.lead_id if receipt else None,
                     receipt.score if receipt else None, receipt.next_action if receipt else None,
                     category, code, datetime.now(timezone.utc).isoformat(),
                     round((perf_counter()-tick)*1000, 2), run_id))
        # The receipt is deliberately small. Fetch customer details only through the CRM.
        return {**receipt.model_dump(), "integration_id": run_id}

    @api.post("/instagram", response_model=GatewayReceipt)
    async def instagram(item: Instagram, request: Request):
        return await submit("instagram", item, request)

    @api.post("/website", response_model=GatewayReceipt)
    async def website(item: Website, request: Request):
        return await submit("website", item, request)

    return api
