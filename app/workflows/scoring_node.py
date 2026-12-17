"""LangGraph scoring node returning a partial workflow state update."""
import copy

from app.database import repository as repo
from app.database.connection import read_transaction
from app.workflows.nodes import restore
from app.workflows.state import Execution, LeadWorkflowState


def scoring(state: LeadWorkflowState, ctx: Execution) -> dict:
    """Evaluate deterministic lead score and routing without mutating CRM state or sending messages."""
    with read_transaction(ctx.engine.path) as db:
        prior, _ = repo.lookup(db, ctx.lead)
    r = copy.deepcopy(restore(state, ctx))
    decision, _ = ctx.engine.plan(ctx.lead, prior, r)
    return {
        "score": decision,
        "selected_action": decision["route"],
        "review_reason": decision["flag"],
        # Keep event-only facts for restart. The commit re-reads current customer history.
        "missing_fields": r.qualification.missing_fields,
        "clarification_questions": r.qualification.clarification_questions,
        "extraction_confidence": r.qualification.extraction_confidence,
    }
