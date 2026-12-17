"""Probe the configured CRM without creating or modifying a database."""

import sqlite3
from contextlib import closing
from pathlib import Path


def database_available(path: str) -> bool:
    try:
        uri = Path(path).resolve().as_uri() + "?mode=ro"
        with closing(sqlite3.connect(uri, uri=True, timeout=1)) as db:
            db.execute("SELECT id FROM leads LIMIT 0")
    except (OSError, ValueError, sqlite3.Error):
        return False
    return True
