"""FastAPI factory for the local synthetic lead desk."""

import logging
import sqlite3
from contextlib import asynccontextmanager
from ipaddress import ip_address
from pathlib import Path
from time import perf_counter
from uuid import UUID, uuid4

from fastapi import FastAPI, Request, Response
from fastapi.exception_handlers import http_exception_handler
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException
from starlette.middleware.base import RequestResponseEndpoint

from .api.routes import build_router
from .api.qualification import qualification_router
from .api.workflows import workflow_router
from .api.n8n import router as n8n_router
from .api.scoring import scoring_router
from .api.guardrails import guardrail_router
from .api.actions import actions_router
from .api.handovers import handovers_router
from .api.representatives import representatives_router
from .api.feedback import feedback_router
from .api.analytics import analytics_router
from .api.evaluation import evaluation_router
from .config import Settings, load_settings
from .engine import Conflict, Engine, Offline
from .services.bootstrap import build_engine
from .utils.logging import configure_logging

WEB = Path(__file__).with_name("web")


def validation_detail(exc: RequestValidationError) -> str:
    """Use only known field names and fixed messages, never raw validation input."""
    issue = exc.errors()[0]
    kind = issue["type"]
    if kind == "json_invalid":
        return "Malformed JSON body."
    if kind == "extra_forbidden":
        return "Unexpected field in request."
    field = issue["loc"][-1] if issue["loc"] else None
    messages = {
        "email": "Provide a valid email address.",
        "phone": "Provide a valid Indian mobile number.",
        "username": "Provide a valid Instagram username.",
        "mid": "Provide a valid Instagram event ID.",
        "submission_id": "Provide a valid website submission ID.",
        "text": "Provide a nonblank message of at most 4000 characters.",
        "message": "Provide a nonblank message of at most 4000 characters.",
        "timestamp": "Provide an ISO 8601 timestamp with a UTC offset.",
        "message_type": "Unsupported message type.",
        "form_type": "Unsupported form type.",
        "form": "Provide a valid form object.",
        "sender": "Provide a valid Instagram sender.",
    }
    return messages.get(field, "Check the input fields and try again.")


def failure(request: Request, detail: str, status: int) -> JSONResponse:
    return JSONResponse(
        {"success": False, "detail": detail,
         "correlation_id": str(request.state.correlation_id)},
        status,
    )


def local_request(request: Request) -> bool:
    if request.client is None:
        return False
    peer = request.client.host
    if peer == "testclient":
        return request.url.hostname in ("testserver", "localhost", "127.0.0.1", "::1")
    try:
        return ip_address(peer).is_loopback and request.url.hostname in (
            "localhost", "127.0.0.1", "::1"
        )
    except ValueError:
        return False


def create(
    engine: Engine | None = None, *, settings: Settings | None = None
) -> FastAPI:
    config = settings or load_settings()
    logger = configure_logging(config.log_level)
    service = engine if engine is not None else build_engine(config)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        # Each invocation owns and closes its own saver connection.
        with service.workflows.session():
            pass
        try:
            yield
        finally:
            service.workflows.store.flush()

    app = FastAPI(title="Relay · synthetic lead desk", version="1.0", lifespan=lifespan)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[
            "http://localhost:5173",
            "http://127.0.0.1:5173",
            "http://localhost:4173",
            "http://127.0.0.1:4173",
        ],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    if WEB.is_dir():
        app.mount("/static", StaticFiles(directory=WEB), name="web")

    @app.middleware("http")
    async def log_request(
        request: Request, call_next: RequestResponseEndpoint
    ) -> Response:
        start = perf_counter()
        request.state.correlation_id = uuid4()
        # Only validated UUIDs are accepted from a local integration.
        if request.url.path in ("/webhooks/instagram", "/webhooks/website"):
            try:
                request.state.correlation_id = UUID(request.headers["X-Relay-Correlation-ID"])
            except (KeyError, ValueError):
                pass
        status = 500
        try:
            # Only the authenticated ASGI host can set this in-process scope key.
            # It is never read from HTTP headers, query parameters or client data.
            if request.scope.get("relay.staff_session") is not True and not local_request(request):
                status = 403
                response = failure(request, "Local access only.", status)
            elif (request.headers.get("content-length")
                  and request.headers["content-length"].isdigit()
                  and int(request.headers["content-length"]) > 65536):
                status = 413
                response = failure(request, "Request payload exceeds maximum allowed size.", status)
            else:
                response = await call_next(request)
            response.headers["X-Correlation-ID"] = str(request.state.correlation_id)
            status = response.status_code
            return response
        finally:
            logger.log(
                logging.ERROR if status >= 500 else logging.INFO,
                "http_request",
                extra={
                    "status": status,
                    "correlation_id": request.state.correlation_id,
                    "method": request.method,
                    "duration_ms": round((perf_counter() - start) * 1000),
                },
            )

    @app.exception_handler(HTTPException)
    async def http_error(request: Request, exc: HTTPException) -> Response:
        # Invalid byte encodings fail before FastAPI constructs a validation error.
        if exc.status_code == 400 and request.url.path.startswith("/webhooks/"):
            return failure(request, "Malformed JSON body.", 422)
        if request.url.path.startswith(("/api/v1/workflows/", "/leads/")) and exc.status_code in (401, 403, 503):
            return failure(request, exc.detail, exc.status_code)
        return await http_exception_handler(request, exc)

    @app.exception_handler(sqlite3.Error)
    async def storage_error(request: Request, exc: sqlite3.Error) -> JSONResponse:
        return failure(request, "CRM temporarily unavailable.", 503)

    @app.exception_handler(RuntimeError)
    async def workflow_error(request: Request, exc: RuntimeError) -> JSONResponse:
        return failure(request, "Workflow processing failed. Retry the same event.", 503)

    @app.exception_handler(Conflict)
    @app.exception_handler(Offline)
    @app.exception_handler(KeyError)
    @app.exception_handler(RequestValidationError)
    async def error(request: Request, exc: Exception) -> JSONResponse:
        if isinstance(exc, RequestValidationError):
            return failure(request, validation_detail(exc), 422)
        if isinstance(exc, KeyError):
            return failure(request, "Record not found.", 404)
        status = 503 if isinstance(exc, Offline) else 409
        return failure(request, str(exc), status)

    @app.get("/")
    def index() -> Response:
        homepage = WEB / "index.html"
        if homepage.is_file():
            return FileResponse(homepage)
        return RedirectResponse("/docs")

    # Preserve the legacy synthetic replay harness only for injected development engines.
    replay_fixture = engine is not None and config.app_env == "development" and service.extractor.mode == "replay"
    app.include_router(build_router(service, config, replay_fixture=replay_fixture))
    app.include_router(qualification_router(service.extractor))
    app.include_router(workflow_router(service, config))
    app.include_router(n8n_router(service, config))
    app.include_router(scoring_router(service, config))
    app.include_router(guardrail_router(service, config))
    app.include_router(actions_router(service, config))
    app.include_router(handovers_router(service, config))
    app.include_router(representatives_router(service, config))
    app.include_router(feedback_router(service, config))
    app.include_router(analytics_router(service, config))
    app.include_router(evaluation_router(config))
    logger.info("app_ready")
    return app
