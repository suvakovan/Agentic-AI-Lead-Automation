"""Loopback-only diagnostics. No CRM changes or workflow actions."""

from fastapi import APIRouter, Request, Response

from app.extract import Extractor, digest, prompts
from app.schema import Website, normalize
from app.schemas.qualification import Enquiry, QualificationResponse


def qualification_router(agent: Extractor) -> APIRouter:
    router = APIRouter(prefix="/api/v1", tags=["Qualification"])

    @router.get("/llm/status")
    def status() -> dict:
        """Configuration only. This endpoint never contacts a model."""
        config = agent.settings
        provider = agent.live_provider
        secret = {"nvidia": config.nvidia_api_key, "groq": config.groq_api_key}.get(
            provider.name, config.relay_api_key
        )
        return {
            "mode": agent.mode, "provider": provider.name, "model": provider.model,
            "active_model": agent.model, "credential_configured": bool(secret.get_secret_value().strip()),
            "prompt_version": agent.version, "timeout_seconds": config.llm_timeout_seconds,
            "max_attempts": agent.limit, "temperature": config.llm_temperature,
            "max_tokens": config.llm_max_tokens, "review_threshold": config.llm_review_threshold,
        }

    @router.get("/llm/prompts")
    def versions() -> dict:
        """Public metadata for the shared Facts schema."""
        available = []
        for version in ("v1", "v2"):
            normal, repair = prompts(version)
            available.append({"version": version, "prompt_hash": digest(normal),
                              "repair_hash": digest(repair)})
        return {"active": agent.version, "versions": available}

    @router.post("/qualify", responses={503: {"model": QualificationResponse}})
    def qualify(body: Enquiry, request: Request, response: Response) -> QualificationResponse:
        """Test one synthetic enquiry. Live mode may incur an inference charge."""
        trace = str(request.state.correlation_id)
        lead = normalize(Website(submission_id=trace, form={
            "message": body.text, **body.provided.model_dump(exclude_none=True)
        }))
        result = agent.qualify(lead)
        if result.meta.get("failed"):
            response.status_code = 503
        return QualificationResponse(
            correlation_id=trace, qualification=result.qualification,
            inference={**result.meta, "lead_id": None, "event": digest(trace)},
        )

    return router
