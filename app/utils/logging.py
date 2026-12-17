"""Emit only known events and safe metadata, never free-form request data."""

import json
import logging
from uuid import UUID
from datetime import datetime, timezone


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        known = record.msg in ("app_ready", "http_request")
        created = datetime.fromtimestamp(record.created, timezone.utc)
        data: dict[str, str | int] = {
            "timestamp": created.isoformat(),
            "level": record.levelname,
            "event": record.msg if known else "[masked]",
        }
        method = getattr(record, "method", None)
        trace = getattr(record, "correlation_id", None)
        if isinstance(trace, UUID):
            data["correlation_id"] = str(trace)
        if method in ("GET", "POST", "HEAD", "OPTIONS", "PUT", "PATCH", "DELETE"):
            data["method"] = method
        for name in ("status", "duration_ms"):
            value = getattr(record, name, None)
            if isinstance(value, int):
                data[name] = value
        return json.dumps(data)


def configure_logging(level: str) -> logging.Logger:
    logger = logging.getLogger("app")
    handler = logging.StreamHandler()
    handler.setFormatter(JsonFormatter())
    logger.handlers = [handler]
    logger.setLevel(level)
    logger.propagate = False
    # The middleware replaces the raw access log, which includes query strings.
    logging.getLogger("uvicorn.access").disabled = True
    return logger
