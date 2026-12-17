"""Provider construction shared by the API and workflow."""

import httpx

from app.config import Settings
from app.llm.base import Provider
from app.llm.providers import GroqProvider, HttpProvider, NvidiaProvider


def create_provider(
    settings: Settings,
    transport: httpx.BaseTransport | None = None,
) -> Provider:
    if settings.llm_provider == "groq":
        return GroqProvider(settings, transport)
    if transport is not None or settings.llm_provider == "httpx":
        return HttpProvider(settings, transport)
    return NvidiaProvider(settings)
