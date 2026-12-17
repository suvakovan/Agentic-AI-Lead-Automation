"""Offline checks for settings, logging, database readiness and HTTP wiring."""

import json
import logging
import os
from contextlib import redirect_stderr
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

import httpx
from fastapi.testclient import TestClient
from pydantic import SecretStr, ValidationError

from app.config import Settings, load_settings
from app.main import create
from app.services.bootstrap import build_engine
from evaluation.samples import sample


class SetupTests(TestCase):
    def setUp(self) -> None:
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.db = self.root / "synthetic.db"
        self.config = Settings(database_path=str(self.db))

    def test_defaults_and_legacy_overrides(self) -> None:
        env = self.root / ".env"
        with patch.dict(os.environ, {}, clear=True):
            defaults = load_settings(env)
            self.assertEqual(defaults.mode, "replay")
            self.assertEqual(defaults.llm_model, "openai/gpt-oss-20b")
            env.write_text(
                "RELAY_DB=legacy.db\nPROMPT_VERSION=v2\nLLM_MODEL=file-model\n"
                "LOG_LEVEL=debug\nRELAY_INPUT_USD_PER_M=\n",
                encoding="utf8",
            )
            self.assertEqual(load_settings(env).database_path, "legacy.db")
            os.environ.update(
                DATABASE_PATH="override.db", RELAY_PROMPT="v1", RELAY_MODEL="mock"
            )
            settings = load_settings(env)
            self.assertEqual(settings.database_path, "override.db")
            self.assertEqual(settings.prompt_version, "v1")
            self.assertEqual(settings.llm_model, "mock")
            self.assertEqual(settings.log_level, "DEBUG")
            self.assertIsNone(settings.relay_input_usd_per_m)
            self.assertNotIn("LOG_LEVEL", os.environ)

    def test_invalid_settings_fail_without_echoing_values(self) -> None:
        for field, value in (
            ("mode", "invalid-mode"),
            ("prompt_version", "../unknown"),
            ("log_level", "private-placeholder"),
            ("max_retry_attempts", 0),
            ("llm_timeout_seconds", -1),
        ):
            with self.subTest(field=field), self.assertRaises(ValidationError) as error:
                Settings.model_validate({field: value})
            self.assertNotIn("input_value", str(error.exception))

    def test_api_and_sqlite_health(self) -> None:
        with TestClient(create(settings=self.config)) as client:
            home = client.get("/", follow_redirects=False)
            self.assertEqual(home.status_code, 307)
            self.assertEqual(home.headers["location"], "/docs")
            for path in ("/docs", "/redoc", "/openapi.json", "/api/evaluation"):
                self.assertEqual(client.get(path).status_code, 200)
            self.assertEqual(client.get("/api/demo").json()["mode"], "replay")
            self.assertEqual(client.get("/health").json(), {"status": "ok", "database": "ok"})
            self.assertEqual(client.get("/leads").json(), [])
            self.db.rename(self.root / "offline.db")
            unavailable = client.get("/health")
            self.assertEqual(unavailable.status_code, 503)
            self.assertNotIn(str(self.root), unavailable.text)
            self.assertFalse(self.db.exists())

    def test_no_sensitive_values_in_settings_or_logs(self) -> None:
        marker = "synthetic-private-value"
        config = self.config.model_copy(update={"groq_api_key": SecretStr(marker)})
        self.assertNotIn(marker, repr(config) + config.model_dump_json())
        stream = StringIO()
        with redirect_stderr(stream), TestClient(create(settings=config)) as client:
            client.get("/health", params={"token": marker}, headers={"Authorization": marker})
            logging.getLogger("app").error(
                "Bearer %s", marker, extra={"email": "synthetic@example.test"}
            )
        output = stream.getvalue()
        self.assertNotIn(marker, output)
        self.assertNotIn("synthetic@example.test", output)
        events = [json.loads(line)["event"] for line in output.splitlines()]
        self.assertIn("http_request", events)
        self.assertIn("[masked]", events)

    def test_mock_provider_timeout_and_attempts(self) -> None:
        config = Settings(
            database_path=str(self.db),
            mode="live",
            groq_api_key=SecretStr("synthetic-only"),
            relay_endpoint="https://provider.example.test/chat",
            max_retry_attempts=2,
            llm_timeout_seconds=4.5,
        )
        engine = build_engine(config)
        calls = []

        def provider(request: httpx.Request) -> httpx.Response:
            self.assertNotIn("authorization", request.headers)
            calls.append(request.extensions["timeout"]["read"])
            return httpx.Response(429)

        engine.extractor.transport = httpx.MockTransport(provider)
        record = engine.ingest(sample("H1"))
        self.assertEqual(calls, [4.5, 4.5])
        self.assertEqual(record["status"], "Review")
        errors = [item for item in record["history"] if item["step"] == "exception"]
        self.assertEqual(errors[0]["detail"]["attempts"], 2)
