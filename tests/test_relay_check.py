"""Offline unit tests for relay_check.py using a local loopback mock HTTP server."""

import json
import os
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
from unittest import TestCase
from unittest.mock import patch

import relay_check


class _MockNvidiaHandler(BaseHTTPRequestHandler):
    status_code = 200
    delay_seconds = 0.0
    captured_auth: str | None = None

    def log_message(self, format: str, *args: object) -> None:  # noqa: A002
        return

    def do_POST(self) -> None:  # noqa: N802
        type(self).captured_auth = self.headers.get("Authorization")
        # Drain the POST body before closing an error response. Windows can
        # otherwise reset the socket before the client reads the HTTP status.
        self.rfile.read(int(self.headers.get("Content-Length", "0")))
        if self.delay_seconds > 0:
            time.sleep(self.delay_seconds)
        if self.status_code != 200:
            self.send_response(self.status_code)
            self.send_header("Content-Length", "0")
            if self.status_code == 302:
                self.send_header("Location", "http://127.0.0.1:1/redirect")
            self.end_headers()
            return
        body = json.dumps({"choices": [{"message": {"content": "OK"}}]}).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


class RelayCheckTests(TestCase):
    def setUp(self) -> None:
        _MockNvidiaHandler.status_code = 200
        _MockNvidiaHandler.delay_seconds = 0.0
        _MockNvidiaHandler.captured_auth = None
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), _MockNvidiaHandler)
        self.thread = Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.endpoint = f"http://127.0.0.1:{self.server.server_port}/chat/completions"

    def tearDown(self) -> None:
        self.server.shutdown()
        self.server.server_close()

    def test_nvidia_pass_and_http_statuses(self) -> None:
        code, line = relay_check.probe_nvidia(
            "synthetic-only-key",
            endpoint=self.endpoint,
            model=relay_check.DEFAULT_NVIDIA_MODEL,
        )
        self.assertEqual(code, 0)
        self.assertTrue(line.startswith("NVIDIA PASS"))
        self.assertEqual(_MockNvidiaHandler.captured_auth, "Bearer synthetic-only-key")

        for status in (302, 400, 401, 403, 429):
            with self.subTest(status=status):
                _MockNvidiaHandler.status_code = status
                code, line = relay_check.probe_nvidia(
                    "synthetic-only-key",
                    endpoint=self.endpoint,
                    model=relay_check.DEFAULT_NVIDIA_MODEL,
                )
                self.assertEqual(code, 1)
                self.assertEqual(line, f"HTTP {status}")

    def test_timeout_and_empty_key_and_unapproved_host(self) -> None:
        _MockNvidiaHandler.delay_seconds = 0.4
        code, line = relay_check.probe_nvidia(
            "synthetic-only-key",
            endpoint=self.endpoint,
            model=relay_check.DEFAULT_NVIDIA_MODEL,
            timeout=0.1,
        )
        self.assertEqual(code, 1)
        self.assertEqual(line, "Timeout")

        code, line = relay_check.probe_nvidia(
            "   ",
            endpoint=self.endpoint,
            model=relay_check.DEFAULT_NVIDIA_MODEL,
        )
        self.assertEqual(code, 2)
        self.assertIn("No NVIDIA API key", line)

        with self.assertRaises(ValueError):
            relay_check.probe_nvidia(
                "synthetic-only-key",
                endpoint="https://unapproved.example.test/v1/chat/completions",
                model=relay_check.DEFAULT_NVIDIA_MODEL,
            )

    def test_read_app_mode_and_hidden_prompt_main(self) -> None:
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / ".env").write_text("RELAY_MODE=replay\n", encoding="utf-8")
            with patch.dict(os.environ, {}, clear=True):
                mode, _, _ = relay_check.read_app_mode(root)
                self.assertEqual(mode, "replay")
            with patch.dict(os.environ, {"LLM_MODE": "offline"}, clear=True):
                mode, _, _ = relay_check.read_app_mode(root)
                self.assertEqual(mode, "offline")

        stdout = StringIO()
        with patch("getpass.getpass", return_value="synthetic-hidden-secret"), patch("sys.stdout", stdout):
            code = relay_check.main(["--nvidia", "--endpoint", self.endpoint])
        output = stdout.getvalue()
        self.assertEqual(code, 0)
        self.assertIn("APP MODE", output)
        self.assertIn("NVIDIA PASS", output)
        self.assertNotIn("synthetic-hidden-secret", output)
