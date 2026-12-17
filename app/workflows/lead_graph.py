"""The compiled graph is the only event orchestrator."""
from langgraph.graph import END, START, StateGraph

from . import nodes, scoring_node
from .state import Execution, LeadWorkflowState

RECURSION_LIMIT = 32


def compile_graph(saver=None):
    graph = StateGraph(LeadWorkflowState, context_schema=Execution)
    steps = {
        "intake":nodes.intake, "idempotency":nodes.idempotency,
        "replay_receipt":nodes.outcome, "identity":nodes.identity, "guardrails":nodes.guardrails,
        "qualify":nodes.qualification, "screened_qualification":nodes.qualification,
        "validate":nodes.validate, "retry_outcome":retry_outcome, "error_review":nodes.exhausted,
        "clarify":nodes.clarification, "score_and_route":scoring_node.scoring,
        "store_invite":nodes.commit, "store_follow_up":nodes.commit, "store_park":nodes.commit,
        "store_review":nodes.commit, "store_opt_out":nodes.commit, "store_protected":nodes.commit,
        "human_review":nodes.human_review, "apply_review":nodes.apply_review, "finalize":nodes.finalize,
    }
    for name,fn in steps.items():
        graph.add_node(name,nodes.traced(name,fn))
    graph.add_edge(START,"intake")
    graph.add_edge("intake","idempotency")
    graph.add_conditional_edges("idempotency",lambda s:s["duplicate"],{True:"replay_receipt",False:"identity"})
    graph.add_edge("identity","guardrails")
    graph.add_conditional_edges("guardrails",guard_branch,["store_protected","screened_qualification","qualify"])
    for name in ("qualify","screened_qualification"):
        graph.add_conditional_edges(name,lambda s:bool(s["validation_errors"] or s["retry_count"]),
                                    {True:"retry_outcome",False:"validate"})
    graph.add_conditional_edges("retry_outcome",lambda s:bool(s["validation_errors"]),
                                {True:"error_review",False:"validate"})
    graph.add_conditional_edges("validate",validation_branch,["error_review","clarify","score_and_route"])
    graph.add_edge("error_review","score_and_route")
    graph.add_edge("clarify","score_and_route")
    graph.add_conditional_edges("score_and_route",lambda s:s["selected_action"],
                                {a:"store_"+a for a in ("invite","follow_up","park","review","opt_out")})
    for name in (*[n for n in steps if n.startswith("store_")],"replay_receipt"):
        graph.add_conditional_edges(name,lambda s:s["requires_human_review"],
                                    {True:"human_review",False:"finalize"})
    graph.add_edge("human_review","apply_review")
    graph.add_edge("apply_review","finalize")
    graph.add_edge("finalize",END)
    return graph.compile(checkpointer=saver)


def guard_branch(state):
    if state["conflict"] or state["protected"]:
        return "store_protected"
    return "qualify" if state["risk"]=="normal" else "screened_qualification"


def validation_branch(state):
    if state["validation_errors"]:
        return "error_review"
    if state["missing_fields"] and state["risk"]=="normal":
        return "clarify"
    return "score_and_route"


def retry_outcome(state, ctx):
    # The Phase 4 extractor has already spent its retry budget, including repair.
    return {"action_status":"extraction_failed" if state["validation_errors"] else "recovered"}

