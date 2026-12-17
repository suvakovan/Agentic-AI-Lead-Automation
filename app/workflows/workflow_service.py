"""Serialize entry to event threads and expose safe workflow projections."""
from contextlib import contextmanager, suppress
import sqlite3
from uuid import UUID, uuid4

from langgraph.types import Command
from langsmith import tracing_context

from app.database.repository import Conflict, Offline, pack
from app.database.connection import read_transaction
from app.extract import digest
from app.schema import Instagram, Website, WhatsApp, normalize
from app.utils.normalization import screen_text
from . import nodes
from .checkpoint import Checkpoints
from .lead_graph import RECURSION_LIMIT, compile_graph
from .state import Execution, ReviewInput, Start


class WorkflowService:
    def __init__(self, engine):
        self.engine = engine
        self.store = Checkpoints(engine.path)

    @contextmanager
    def session(self):
        # Sync FastAPI routes can run on distinct worker threads. Each graph
        # session owns its SQLite connection and releases it on exit.
        with self.store.saver() as saver, tracing_context(enabled=False):
            yield compile_graph(saver)

    @staticmethod
    def config(run):
        return {"configurable":{"thread_id":run["thread"]},"recursion_limit":RECURSION_LIMIT}

    def ingest(self, item: Website | Instagram | WhatsApp, *, correlation_id=None):
        lead = normalize(item)
        event = digest(lead.source+":"+lead.key)
        signature = "v3:"+digest(pack(item.model_dump(mode="json")))
        legacy = ()
        if (lead.message_type in ("direct_message","contact_form") and not lead.metadata
                and not lead.source_timestamp and not lead.provided.model_dump(exclude_none=True)):
            old = lead.model_dump(include={"name","email","phone","handle","key","source","text"})
            old["text"] = screen_text(lead.original_text)
            legacy = (digest(pack(old)),digest(pack(lead.model_dump())))
        correlation = str(UUID(correlation_id)) if correlation_id else str(uuid4())
        with self.store.ownership(event):
            # An old CRM may predate the workflow store. Check its fingerprint
            # before reserving so a changed replay cannot poison the original ID.
            if not self.store.reserve_reference(event):
                candidate = Execution(self.engine, {"event":event, "fingerprint":signature,
                                                     "correlation":correlation}, lead, legacy)
                nodes.receipt(candidate)
            run = self.store.reserve(event, signature, correlation, self.engine.extractor.limit)
            ctx = Execution(self.engine,run,lead,legacy)
            with self.session() as graph:
                config = self.config(run)
                snap = graph.get_state(config)
                if snap.values and (snap.interrupts or not snap.next or snap.values.get("review_decision")):
                    ctx.receipt = nodes.receipt(ctx)
                    if ctx.receipt is None:
                        raise Conflict("Checkpoint has no matching CRM receipt")
                else:
                    initial = None
                    if not snap.values:
                        initial = Start(workflow_id=run["workflow"],thread_id=run["thread"],
                                        correlation_id=run["correlation"],event_id=event,source=lead.source,
                                        execution_mode=self.engine.extractor.mode,
                                        started_at=run["started"]).model_dump(mode="json")
                    if (snap.values and snap.values.get("execution_mode") != self.engine.extractor.mode
                            and nodes.receipt(ctx) is None):
                        raise Conflict("Restore the original execution mode to continue this event.")
                    try:
                        graph.invoke(initial, config, context=ctx, durability="sync")
                    except (Conflict, Offline, sqlite3.Error):
                        raise
                    except Exception:
                        # The per-node trace remains available if the CRM itself is down.
                        with suppress(Offline, sqlite3.Error):
                            self.engine.record_ingestion_failure(event, run["correlation"])
                        raise
                    self.store.clear_error(run["workflow"])
                    snap = graph.get_state(config)
                record = ctx.receipt or nodes.receipt(ctx)
                return {**record,"workflow_id":run["workflow"],
                        "workflow_status":snap.values["workflow_status"]}

    def status(self, workflow):
        run = self.store.lookup(workflow)
        with self.session() as graph:
            snap = graph.get_state(self.config(run))
        s = snap.values
        meta = s.get("model_metadata", {})
        workflow_status = s.get("workflow_status", "reserved")
        node = s.get("current_node")
        if snap.interrupts:
            node = "human_review"
        if run["last_error"]:
            workflow_status, node = "failed", run["failed_node"]
        can_review = bool(snap.interrupts)
        crm_status = s.get("crm_status")
        if can_review:
            with read_transaction(self.engine.path) as db:
                current = db.execute("SELECT status FROM leads WHERE id=?", (s["lead_id"],)).fetchone()
            if current is None:
                raise Conflict("Pending review has no matching CRM lead")
            crm_status = current["status"]
        return {
            "workflow_id": workflow, "correlation_id": run["correlation"], "event_id": run["event"],
            "lead_id": s.get("lead_id"), "execution_mode": s.get("execution_mode"),
            "current_node": node, "workflow_status": workflow_status, "crm_status": crm_status,
            "selected_action": s.get("selected_action"), "action_status": s.get("action_status"),
            "review_reason": s.get("review_reason"), "review_decision": s.get("review_decision"),
            "awaiting_decision": can_review, "completed_nodes": s.get("completed_nodes", []),
            "started_at": run["started"], "updated_at": s.get("updated_at"),
            "error_category": run["last_error"] or next(iter(s.get("validation_errors", [])), None),
            "inference_attempts": run["attempts"], "retry_count": s.get("retry_count", 0),
            "processing_latency_ms": s.get("processing_latency_ms"), "score": s.get("score"),
            "qualification": s.get("qualification_result"), "missing_fields": s.get("missing_fields", []),
            "budget_currency": s.get("budget_currency"), "risk_flags": s.get("risk_flags", []),
            "extraction_confidence": s.get("extraction_confidence"), "provider": meta.get("provider"),
            "model_name": meta.get("model"), "prompt_version": meta.get("prompt"),
            "tokens_in": meta.get("tokens_in") if meta.get("usage_complete") else None,
            "tokens_out": meta.get("tokens_out") if meta.get("usage_complete") else None,
            "estimated_cost_usd": meta.get("estimated_cost_usd"),
            "clarification_questions": s.get("clarification_questions", []),
        }

    def resume(self, workflow, decision: ReviewInput):
        decision = ReviewInput.model_validate(decision)
        run = self.store.lookup(workflow)
        with self.store.ownership(run["event"]), self.session() as graph:
            config = self.config(run)
            snap = graph.get_state(config)
            if snap.interrupts:
                command = Command(resume=decision.model_dump())
            elif snap.values.get("review_decision")==decision.decision and snap.next:
                command = None  # Crash after accepting a decision, before finalization.
            elif snap.values.get("review_decision")==decision.decision and not snap.next:
                return self.status(workflow)
            else:
                raise Conflict("Workflow has no pending decision matching this request")
            graph.invoke(command,config,context=Execution(self.engine,run),durability="sync")
            self.store.clear_error(workflow)
        return self.status(workflow)

