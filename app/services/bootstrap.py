"""Compose the graph-backed engine and configured qualification service."""

from app.config import Settings
from app.engine import Engine
from app.extract import Extractor


def build_engine(settings: Settings) -> Engine:
    extractor = Extractor(settings.prompt_version, settings.mode, settings=settings)
    return Engine(
        settings.database_path,
        extractor,
        max_attempts=settings.max_retry_attempts,
    )
