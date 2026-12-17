"""Workflow steps. Raw enquiries and CRM receipts live only in invocation context."""
import sqlite3
from datetime import datetime, timezone
from time import perf_counter

from langgraph.errors import GraphInterrupt
from langgraph.runtime import Runtime
from langgraph.types import interrupt

from app.agents.evidence import Signals, inspect, verify
from app.database import repository as repo
from app.database.connection import read_transaction
from app.engine import PROTECTED
from app.extract import Result, assessment, attempt_allowed, digest, redact
from app.policy import screen
from app.schema import Facts, empty
from app.schemas.intake import Provided
from app.schemas.qualification import Qualification
from .state import Execution, LeadWorkflowState, ReviewInput, Start


def traced(name, fn):
    def node(state: LeadWorkflowState, runtime: Runtime[Execution]) -> dict:
        ctx = runtime.context
        start, tick = repo.now(), perf_counter()
        output, category, result = {}, None, "ok"
        try:
            output = fn(state, ctx)
            return {**output, "updated_at": repo.now(), "current_node": name,
                    "completed_nodes": [name]}
        except GraphInterrupt:
            result = "paused"
            raise
        except (repo.Conflict, repo.Offline):
            result, category = "failed", "crm_unavailable_or_conflict"
            raise
        except Exception:
            result, category = "failed", "processing_error"
            raise RuntimeError("Workflow processing failed.") from None
        finally:
            current = {**state, **output}
            meta = current.get("model_metadata", {})
            ctx.engine.workflows.store.trace(ctx.run["workflow"], name, dict(
                workflow_id=ctx.run["workflow"], correlation_id=ctx.run["correlation"],
                event_id=ctx.run["event"], lead_id=current.get("lead_id"),
                node=name, started_at=start, ended_at=repo.now(), duration_ms=round((perf_counter()-tick)*1000,3),
                result=result, selected_action=current.get("selected_action"), retry_count=current.get("retry_count",0),
                provider=meta.get("provider"), prompt_version=meta.get("prompt"), tokens_in=meta.get("tokens_in"),
                tokens_out=meta.get("tokens_out"), error_category=category or next(iter(current.get("validation_errors",[])),None)))
    return node


def intake(state: LeadWorkflowState, ctx: Execution) -> dict:
    Start.model_validate({key:state[key] for key in Start.model_fields})
    return {"workflow_status":"running","sanitized_message":digest(ctx.lead.text)}


def receipt(ctx):
    def read(db):
        return repo.replay(db,ctx.run["event"],ctx.run["fingerprint"],ctx.legacy)
    try:
        with read_transaction(ctx.engine.path) as db:
            return read(db)
    except sqlite3.Error:
        # A legacy receipt may require materialization. A missing CRM uses the
        # existing retry and durable incident queue without recreating the CRM.
        return ctx.engine.transact(ctx.run["event"], read, correlation_id=ctx.run["correlation"])


def idempotency(state: LeadWorkflowState, ctx: Execution) -> dict:
    ctx.receipt = receipt(ctx)
    return {"duplicate":ctx.receipt is not None}


def identity(state: LeadWorkflowState, ctx: Execution) -> dict:
    with read_transaction(ctx.engine.path) as db:
        ctx.prior, conflicts = repo.lookup(db,ctx.lead)
    prior = ctx.prior or {}
    return {"lead_id":prior.get("id"), "previous_qualification":prior.get("id"),
            "protected":prior.get("status") in PROTECTED, "conflict":bool(conflicts)}


def guardrails(state: LeadWorkflowState, ctx: Execution) -> dict:
    lead = ctx.lead
    risk = screen("\n".join([lead.text,*map(str,lead.provided.model_dump(exclude_none=True).values())]))
    return {"risk":risk}


def material(lead):
    provided = Provided(**{k:redact(v) if isinstance(v,str) else v
                           for k,v in lead.provided.model_dump(exclude_none=True).items()})
    text = redact(lead.text)
    return text, provided, "\n".join([text,*map(str,provided.model_dump(exclude_none=True).values())])


def qualification(state: LeadWorkflowState, ctx: Execution) -> dict:
    workflow = ctx.run["workflow"]
    token = attempt_allowed.set(lambda:ctx.engine.workflows.store.charge(workflow))
    try:
        ctx.result = ctx.engine.extractor.qualify(ctx.lead)
    finally:
        attempt_allowed.reset(token)
    # A dispatch lost to a crash still consumes the event allowance.
    already_charged = ctx.run["attempts"]
    if already_charged:
        meta = ctx.result.meta
        meta["attempts"] += already_charged
        meta["retry_count"] = max(0, meta["attempts"] - 1)
        meta["usage_complete"] = False
        meta["estimated_cost_usd"] = None
        ctx.result.reassess(ctx.result.facts, ctx.engine.extractor.settings.llm_review_threshold)
    facts = ctx.result.facts.model_dump()
    _, _, source = material(ctx.lead)
    refs = {}
    for field in ("company","location"):
        value = facts.pop(field)
        if value is not None:
            index = source.find(value)
            if index >= 0:
                refs[field] = [index,index+len(value)]
    return {"qualification_result":facts, "entity_refs":refs,
            "model_metadata":ctx.result.meta, "retry_count":ctx.result.meta["retry_count"],
            "validation_errors":ctx.result.meta["errors"] if ctx.result.meta.get("failed") else []}


def restore(state, ctx):
    if ctx.result is not None:
        return ctx.result
    text, provided, source = material(ctx.lead)
    facts = dict(state["qualification_result"],company=None,location=None)
    for key,(start,end) in state["entity_refs"].items():
        facts[key] = source[start:end]
    facts = Facts.model_validate(facts)
    meta = dict(state["model_metadata"])
    signals = (inspect(text, Provided() if meta["mode"]=="replay" else provided)
               if state["risk"]=="normal" else Signals())
    q = assessment(facts,signals,meta,ctx.engine.extractor.settings.llm_review_threshold)
    ctx.result = Result(facts,q,meta,signals)
    return ctx.result


def validate(state: LeadWorkflowState, ctx: Execution) -> dict:
    r = restore(state,ctx)
    try:
        q = Qualification.model_validate(r.qualification.model_dump())
        canonical = assessment(r.facts, r.signals, r.meta, ctx.engine.extractor.settings.llm_review_threshold)
        if q != canonical:
            raise ValueError("inconsistent_qualification")
        text, provided, source = material(ctx.lead)
        if r.meta.get("provider") not in ("replay","policy") and not r.meta.get("failed"):
            if verify(r.facts, r.signals, text, provided) != r.facts:
                raise ValueError("unverified_facts")
        if any(value not in source for value in q.supporting_evidence.values()):
            raise ValueError("unsupported_evidence")
        if q.model_dump(include=set(Facts.model_fields)) != r.facts.model_dump():
            raise ValueError("inconsistent_projection")
    except ValueError:
        return {"validation_errors":["invalid_qualification"]}
    return {"missing_fields":q.missing_fields, "supporting_evidence":list(q.supporting_evidence),
            "risk_flags":q.risk_flags, "budget_currency":q.budget_currency,
            "extraction_confidence":q.extraction_confidence, "requires_human_review":q.review_required}


def exhausted(state: LeadWorkflowState, ctx: Execution) -> dict:
    r = restore(state,ctx)
    meta = {**r.meta,"failed":True,"errors":state["validation_errors"],"execution_status":"failed"}
    facts = empty()
    q = assessment(facts,Signals(),meta,ctx.engine.extractor.settings.llm_review_threshold)
    ctx.result = Result(facts,q,meta,Signals())
    return {"model_metadata":meta,"qualification_result":facts.model_dump(exclude={"company","location"}),
            "entity_refs":{},"review_reason":"failure","requires_human_review":True,
            "extraction_confidence":0.0,"missing_fields":q.missing_fields,"clarification_questions":[]}


def clarification(state: LeadWorkflowState, ctx: Execution) -> dict:
    return {"clarification_questions":restore(state,ctx).qualification.clarification_questions[:2]}


def commit(state: LeadWorkflowState, ctx: Execution) -> dict:
    existing = receipt(ctx)
    if existing is None:
        prepared = restore(state,ctx) if "qualification_result" in state else None
        ctx.receipt = ctx.engine.commit_event(ctx.lead,ctx.run["event"],ctx.run["fingerprint"],
                                              ctx.legacy,ctx.run["correlation"],state["risk"],prepared)
    else:
        ctx.receipt = existing
    return outcome(state,ctx)


def outcome(state: LeadWorkflowState, ctx: Execution) -> dict:
    record = ctx.receipt or receipt(ctx)
    decision = record["decision"]
    # Inspect only the committed receipt for this event. Another request may
    # have opened a review or withdrawn consent while inference was in flight.
    entries = []
    for entry in reversed(record["history"]):
        if entry["step"] == "capture":
            break
        entries.append(entry)
    owns_review = record["status"] == "Review" and any(e["step"] == "handover" for e in entries)
    suppressed = any(e["step"] == "action" and e["detail"].get("action") == "suppressed"
                     for e in entries)
    failed = decision.get("flag") in ("failure", "delivery")
    if failed and owns_review:
        action_status = "failed"
    elif suppressed or record["status"] in PROTECTED:
        action_status = "suppressed"
    else:
        action_status = "committed"
    extraction = next((e["detail"] for e in entries if e["step"] == "extraction"), {})
    output = extraction.get("output", {})
    risk = record["fields"]["risk"]
    return {
        "lead_id": record["id"], "crm_status": record["status"], "selected_action": decision["route"],
        "qualification_result": {k:v for k,v in record["fields"].items() if k not in ("company","location")},
        "missing_fields": output.get("missing_fields", []),
        "clarification_questions": [] if extraction.get("suppressed") else output.get("clarification_questions", []),
        "extraction_confidence": output.get("extraction_confidence", 0.0),
        "budget_currency": decision.get("currency") if record["fields"].get("budget_inr") is not None else None,
        "risk_flags": output.get("risk_flags", []) if risk == "normal" else [risk],
        "risk": risk, "score": decision, "review_reason": decision.get("flag"),
        "requires_human_review": owns_review, "action_status": action_status,
        "workflow_status": "pending_review" if owns_review else "running",
    }


def human_review(state: LeadWorkflowState, ctx: Execution) -> dict:
    answer = interrupt({"workflow_id":state["workflow_id"],"lead_id":state["lead_id"],
                        "reason":state["review_reason"],"owner":"Review desk"})
    return {"review_decision":ReviewInput.model_validate(answer).decision}


def apply_review(state: LeadWorkflowState, ctx: Execution) -> dict:
    lid, decision = state["lead_id"], state["review_decision"]
    def apply(db):
        current = repo.lead_row(db,lid)
        previous = db.execute("SELECT detail FROM audit WHERE lead=? AND step='workflow_review' "
                              "AND json_extract(detail,'$.workflow_id')=?", (lid,state["workflow_id"])).fetchone()
        if previous:
            return current
        if current["opted_out"]:
            action = "suppressed"
        elif current["status"] not in ("Review","Assigned"):
            action = "already_resolved"
        else:
            if current["status"]=="Review":
                repo.review(db,lid,None,"Sales reviewer",None)
            if decision in ("reject","unsafe","close"):
                repo.review(db,lid,"Unsafe" if decision=="unsafe" else "Unqualified","Sales reviewer",None)
            action = decision
        repo.audit(db,lid,"workflow_review",workflow_id=state["workflow_id"],decision=decision,action=action)
        return repo.lead_row(db,lid)
    row = ctx.engine.transact(state["event_id"],apply,correlation_id=state["correlation_id"])
    if row["opted_out"]:
        return {"crm_status": row["status"], "requires_human_review": False,
                "selected_action": "opt_out", "action_status": "suppressed",
                "risk": "opt_out", "risk_flags": ["opt_out"], "clarification_questions": []}
    return {"crm_status": row["status"], "requires_human_review": False,
            "selected_action": decision, "action_status": "review_recorded"}


def finalize(state: LeadWorkflowState, ctx: Execution) -> dict:
    elapsed = (datetime.now(timezone.utc)-datetime.fromisoformat(state["started_at"])).total_seconds()
    return {"workflow_status":"completed","processing_latency_ms":round(elapsed*1000,3)}

