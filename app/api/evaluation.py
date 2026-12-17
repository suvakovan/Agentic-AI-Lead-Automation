"""Dashboard-ready Phase 10 evaluation APIs reading persisted artifacts only."""
import json
import re
from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, Header, HTTPException

from app.api.rbac import require_role
from app.config import Settings
from evaluation.config import RESULTS_DIR

RUN_ID_RE = re.compile(r"^[a-zA-Z0-9_-]{3,80}$")


def _load_latest(results_dir: Path = RESULTS_DIR) -> dict:
    latest = results_dir / "latest_summary.json"
    if not latest.is_file():
        return {"status": "no_evaluation_runs"}
    return json.loads(latest.read_text("utf8"))


def evaluation_router(config: Settings, *, results_dir: Path = RESULTS_DIR) -> APIRouter:
    router = APIRouter(prefix="/api/v1/evaluation", tags=["Evaluation Analytics"])

    @router.get("/summary")
    def eval_summary(
        authorization: Annotated[str | None, Header()] = None,
        x_reviewer_role: Annotated[str | None, Header()] = None,
        x_reviewer_id: Annotated[str | None, Header()] = None,
    ) -> dict:
        require_role(config, ("ADMIN", "SALES_MANAGER", "SALES_REP"), authorization, x_reviewer_role, x_reviewer_id)
        return _load_latest(results_dir)

    @router.get("/runs")
    def list_runs(
        authorization: Annotated[str | None, Header()] = None,
        x_reviewer_role: Annotated[str | None, Header()] = None,
        x_reviewer_id: Annotated[str | None, Header()] = None,
    ) -> list[dict]:
        require_role(config, ("ADMIN", "SALES_MANAGER", "SALES_REP"), authorization, x_reviewer_role, x_reviewer_id)
        if not results_dir.is_dir():
            return []
        runs = []
        for d in sorted(results_dir.iterdir(), reverse=True):
            meta = d / "run_metadata.json"
            if d.is_dir() and meta.is_file():
                runs.append(json.loads(meta.read_text("utf8")))
        return runs

    @router.get("/runs/{run_id}")
    def get_run(
        run_id: str,
        authorization: Annotated[str | None, Header()] = None,
        x_reviewer_role: Annotated[str | None, Header()] = None,
        x_reviewer_id: Annotated[str | None, Header()] = None,
    ) -> dict:
        require_role(config, ("ADMIN", "SALES_MANAGER", "SALES_REP"), authorization, x_reviewer_role, x_reviewer_id)
        if not RUN_ID_RE.fullmatch(run_id):
            raise HTTPException(422, "Invalid run_id format.")
        target = (results_dir / run_id / "run_metadata.json").resolve()
        if not str(target).startswith(str(results_dir.resolve())) or not target.is_file():
            raise KeyError("Evaluation run not found")
        return json.loads(target.read_text("utf8"))

    @router.get("/confusion-matrix")
    def eval_confusion_matrix(
        authorization: Annotated[str | None, Header()] = None,
        x_reviewer_role: Annotated[str | None, Header()] = None,
        x_reviewer_id: Annotated[str | None, Header()] = None,
    ) -> dict:
        require_role(config, ("ADMIN", "SALES_MANAGER", "SALES_REP"), authorization, x_reviewer_role, x_reviewer_id)
        data = _load_latest(results_dir)
        return data.get("classification_metrics", {"status": "no_evaluation_runs"})

    @router.get("/prompt-comparison")
    def eval_prompt_comparison(
        authorization: Annotated[str | None, Header()] = None,
        x_reviewer_role: Annotated[str | None, Header()] = None,
        x_reviewer_id: Annotated[str | None, Header()] = None,
    ) -> dict:
        require_role(config, ("ADMIN", "SALES_MANAGER", "SALES_REP"), authorization, x_reviewer_role, x_reviewer_id)
        data = _load_latest(results_dir)
        return data.get("comparison", {"status": "no_evaluation_runs"})

    @router.get("/extraction")
    def eval_extraction(
        authorization: Annotated[str | None, Header()] = None,
        x_reviewer_role: Annotated[str | None, Header()] = None,
        x_reviewer_id: Annotated[str | None, Header()] = None,
    ) -> dict:
        require_role(config, ("ADMIN", "SALES_MANAGER", "SALES_REP"), authorization, x_reviewer_role, x_reviewer_id)
        data = _load_latest(results_dir)
        return data.get("extraction_metrics", {"status": "no_evaluation_runs"})

    @router.get("/routing")
    def eval_routing(
        authorization: Annotated[str | None, Header()] = None,
        x_reviewer_role: Annotated[str | None, Header()] = None,
        x_reviewer_id: Annotated[str | None, Header()] = None,
    ) -> dict:
        require_role(config, ("ADMIN", "SALES_MANAGER", "SALES_REP"), authorization, x_reviewer_role, x_reviewer_id)
        data = _load_latest(results_dir)
        return data.get("routing_metrics", {"status": "no_evaluation_runs"})

    @router.get("/guardrails")
    def eval_guardrails(
        authorization: Annotated[str | None, Header()] = None,
        x_reviewer_role: Annotated[str | None, Header()] = None,
        x_reviewer_id: Annotated[str | None, Header()] = None,
    ) -> dict:
        require_role(config, ("ADMIN", "SALES_MANAGER", "SALES_REP"), authorization, x_reviewer_role, x_reviewer_id)
        data = _load_latest(results_dir)
        return data.get("guardrail_metrics", {"status": "no_evaluation_runs"})

    @router.get("/failures")
    def eval_failures(
        authorization: Annotated[str | None, Header()] = None,
        x_reviewer_role: Annotated[str | None, Header()] = None,
        x_reviewer_id: Annotated[str | None, Header()] = None,
    ) -> dict | list:
        require_role(config, ("ADMIN", "SALES_MANAGER", "SALES_REP"), authorization, x_reviewer_role, x_reviewer_id)
        data = _load_latest(results_dir)
        return data.get("failure_analysis", [])

    @router.get("/latency")
    def eval_latency(
        authorization: Annotated[str | None, Header()] = None,
        x_reviewer_role: Annotated[str | None, Header()] = None,
        x_reviewer_id: Annotated[str | None, Header()] = None,
    ) -> dict:
        require_role(config, ("ADMIN", "SALES_MANAGER", "SALES_REP"), authorization, x_reviewer_role, x_reviewer_id)
        data = _load_latest(results_dir)
        return data.get("latency_metrics", {"status": "no_evaluation_runs"})

    @router.get("/cost")
    def eval_cost(
        authorization: Annotated[str | None, Header()] = None,
        x_reviewer_role: Annotated[str | None, Header()] = None,
        x_reviewer_id: Annotated[str | None, Header()] = None,
    ) -> dict:
        require_role(config, ("ADMIN", "SALES_MANAGER", "SALES_REP"), authorization, x_reviewer_role, x_reviewer_id)
        data = _load_latest(results_dir)
        return data.get("cost_metrics", {"status": "no_evaluation_runs"})

    return router
