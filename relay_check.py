"""Zero-dependency CLI probe for checking official NVIDIA NIM connectivity cleanly.

Uses only the Python standard library so `py -3.12 relay_check.py --nvidia` works
even outside the virtual environment without storing or echoing API keys.
"""

from __future__ import annotations

import argparse
import getpass
import json
import os
import socket
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

DEFAULT_NVIDIA_BASE_URL = "https://integrate.api.nvidia.com/v1"
DEFAULT_NVIDIA_MODEL = "nvidia/nemotron-3.5-super-vl-120b-a12b"
ALLOWED_NVIDIA_HOST = "integrate.api.nvidia.com"
LOOPBACK_HOSTS = frozenset({"127.0.0.1", "localhost", "::1"})


def _parse_env_file(env_path: Path) -> dict[str, str]:
    """Read key=value pairs from a local .env file without modifying os.environ."""
    if not env_path.is_file():
        return {}
    values: dict[str, str] = {}
    for raw_line in env_path.read_text(encoding="utf-8-sig", errors="replace").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, val = line.split("=", 1)
        key = key.strip()
        val = val.strip()
        if len(val) >= 2 and val[0] == val[-1] and val[0] in ("'", '"'):
            val = val[1:-1]
        if key:
            values[key] = val
    return values


def _resolve_setting(names: tuple[str, ...], local_env: dict[str, str], default: str) -> str:
    """Resolve the first configured value across process env and .env aliases."""
    for source in (os.environ, local_env):
        for name in names:
            val = source.get(name)
            if val is not None and val.strip():
                return val.strip()
    return default


def read_app_mode(root: Path | None = None) -> tuple[str, str, str]:
    """Return (mode, nvidia_base_url, nvidia_model) matching app.config precedence."""
    base_dir = root or Path(__file__).resolve().parent
    local_env = _parse_env_file(base_dir / ".env")
    mode = _resolve_setting(("LLM_MODE", "RELAY_MODE"), local_env, "replay").lower()
    base_url = _resolve_setting(("NVIDIA_BASE_URL",), local_env, DEFAULT_NVIDIA_BASE_URL).rstrip("/")
    model = _resolve_setting(("NVIDIA_MODEL",), local_env, DEFAULT_NVIDIA_MODEL)
    return mode, base_url, model


def validate_endpoint_url(url: str) -> str:
    """Allow only the official HTTPS NVIDIA endpoint (or loopback for local unit tests)."""
    parsed = urllib.parse.urlparse(url)
    host = (parsed.hostname or "").lower()
    if host == ALLOWED_NVIDIA_HOST and parsed.scheme == "https":
        return url
    if host in LOOPBACK_HOSTS and parsed.scheme in ("http", "https"):
        return url
    raise ValueError("Refusing to send API key to an unapproved endpoint host.")


class NoRedirect(urllib.request.HTTPRedirectHandler):
    """Keep the bearer credential on the explicitly validated endpoint."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def probe_nvidia(
    api_key: str,
    *,
    endpoint: str,
    model: str,
    timeout: float = 30.0,
) -> tuple[int, str]:
    """Send one minimal request to the NVIDIA endpoint and return (exit_code, status_line)."""
    clean_key = api_key.strip()
    if not clean_key:
        return 2, "ABORTED: No NVIDIA API key was entered."

    target = validate_endpoint_url(endpoint)
    payload = json.dumps({
        "model": model,
        "messages": [{"role": "user", "content": "Reply with OK"}],
        "max_tokens": 16,
        "temperature": 0.0,
        "stream": False,
    }).encode("utf-8")

    request = urllib.request.Request(
        target,
        data=payload,
        method="POST",
        headers={
            "Authorization": f"Bearer {clean_key}",
            "Content-Type": "application/json",
            "Accept": "application/json",
            "User-Agent": "RelayAI-Check/1.0",
        },
    )

    started = time.monotonic()
    try:
        host = (urllib.parse.urlparse(target).hostname or "").lower()
        opener = (
            urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect())
            if host in LOOPBACK_HOSTS
            else urllib.request.build_opener(NoRedirect())
        )
        with opener.open(request, timeout=timeout) as response:
            status = getattr(response, "status", 200)
            body = json.loads(response.read().decode("utf-8", errors="replace"))
            elapsed_ms = round((time.monotonic() - started) * 1000)
            choices = body.get("choices") if isinstance(body, dict) else None
            if status == 200 and isinstance(choices, list) and choices:
                return 0, f"NVIDIA PASS ({elapsed_ms} ms, model={model})"
            return 1, f"HTTP {status} (unexpected response schema)"
    except urllib.error.HTTPError as exc:
        exc.close()
        return 1, f"HTTP {exc.code}"
    except (TimeoutError, socket.timeout):
        return 1, "Timeout"
    except urllib.error.URLError as exc:
        if isinstance(exc.reason, (TimeoutError, socket.timeout)):
            return 1, "Timeout"
        return 1, f"Connection error ({type(exc.reason).__name__})"
    except OSError as exc:
        return 1, f"Connection error ({type(exc).__name__})"
    except json.JSONDecodeError:
        return 1, "Invalid JSON response"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Relay AI direct provider connectivity check")
    parser.add_argument("--nvidia", action="store_true", help="Check NVIDIA NIM API connectivity using a hidden key prompt")
    parser.add_argument("--timeout", type=float, default=30.0, help="Request timeout in seconds (default: 30)")
    parser.add_argument("--endpoint", default=None, help="Override chat/completions endpoint (official NVIDIA or loopback only)")
    args = parser.parse_args(argv)

    mode, base_url, model = read_app_mode()
    print(f"APP MODE {mode}")
    if not args.nvidia:
        parser.print_help()
        return 2

    endpoint = args.endpoint or f"{base_url}/chat/completions"
    print(f"Endpoint: {endpoint}")
    print(f"Model:    {model}")
    try:
        key = getpass.getpass("Enter new NVIDIA API key (input hidden): ")
    except (EOFError, KeyboardInterrupt):
        print("\nCancelled.")
        return 2

    code, summary = probe_nvidia(key, endpoint=endpoint, model=model, timeout=args.timeout)
    print(summary)
    return code


if __name__ == "__main__":
    sys.exit(main())
