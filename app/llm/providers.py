"""Provider boundary. Never surface SDK exceptions, HTTP bodies or reasoning."""

from datetime import datetime, timezone
from email.utils import parsedate_to_datetime

import httpx
import requests

from app.config import Settings
from app.llm.base import Provider, Reply
from app.schema import Facts


__all__ = ["HttpProvider", "NvidiaProvider", "Provider", "ProviderError", "Reply"]


class ProviderError(Exception):
    def __init__(self, code: str, retry: bool = False, delay: float = 0) -> None:
        super().__init__(code)
        self.code, self.retry, self.delay = code, retry, delay


def retry_after(value: str) -> float:
    if value.isascii() and value.isdecimal():
        return float(value)
    try:
        when = parsedate_to_datetime(value)
        return max(0, (when - datetime.now(timezone.utc)).total_seconds())
    except (ValueError, TypeError, OverflowError):
        return 0


def http_error(status: int, header: str) -> ProviderError:
    if status in (401, 403):
        return ProviderError("authentication_failed")
    if status in (400, 422):
        return ProviderError("unsupported_request")
    if status == 429:
        return ProviderError("rate_limited", True, retry_after(header))
    return ProviderError("service_error", status >= 500 or status == 408,
                         retry_after(header))


def reply(content: object, usage: dict) -> Reply:
    def count(key: str, alias: str) -> int | None:
        n = usage.get(key, usage.get(alias))
        return n if type(n) is int and n >= 0 else None

    return Reply(content if isinstance(content, str) else "",
                 count("input_tokens", "prompt_tokens"),
                 count("output_tokens", "completion_tokens"),
                 count("total_tokens", "total_tokens"))


class NvidiaProvider:
    name = "nvidia"

    def __init__(self, settings: Settings) -> None:
        self.config = settings
        self.model = settings.nvidia_model

    def infer(self, system: str, user: str, *, native: bool) -> Reply:
        cfg = self.config
        key = cfg.nvidia_api_key.get_secret_value().strip()
        if not key:
            raise ProviderError("missing_credentials")

        client = None
        try:
            from langchain_nvidia_ai_endpoints import ChatNVIDIA
            from langsmith import tracing_context

            # SDK 1.5 stores last_response on the client. Isolate concurrent calls.
            client = ChatNVIDIA(
                model=self.model, api_key=key, base_url=cfg.nvidia_base_url,
                temperature=cfg.llm_temperature,
                max_completion_tokens=cfg.llm_max_tokens,
                timeout=cfg.llm_timeout_seconds, usage_telemetry_enabled=False,
                disable_streaming=True, cache=False,
            )
            options = {}
            if native:
                options = {
                    "thinking_mode": False,
                    "response_format": {
                        "type": "json_schema",
                        "json_schema": {"name": "LeadFacts", "strict": True,
                                        "schema": Facts.model_json_schema()},
                    },
                }
            with tracing_context(enabled=False):
                result = client.invoke(
                    [("system", system), ("human", user)], **options
                )
            usage = result.usage_metadata or result.response_metadata.get("token_usage")
            return reply(result.content, usage or {})
        except (requests.Timeout, TimeoutError, httpx.TimeoutException):
            raise ProviderError("timeout", True) from None
        except (requests.ConnectionError, httpx.ConnectError):
            raise ProviderError("connection_failure", True) from None
        except Exception:
            # This SDK raises a generic Exception containing the raw HTTP body.
            response = getattr(getattr(client, "_client", None), "last_response", None)
            if response is not None and response.status_code >= 400:
                raise http_error(response.status_code,
                                 response.headers.get("Retry-After", "")) from None
            raise ProviderError("provider_failure", client is not None) from None


class HttpProvider:
    name = "httpx"

    def __init__(self, settings: Settings, transport: httpx.BaseTransport | None) -> None:
        self.config, self.transport = settings, transport
        self.model = settings.llm_model

    def infer(self, system: str, user: str, *, native: bool) -> Reply:
        cfg = self.config
        key = (cfg.groq_api_key if self.name == "groq" else cfg.relay_api_key).get_secret_value()
        if self.name == "groq" and not key.strip():
            raise ProviderError("missing_credentials")
        payload = {
            "model": self.model, "temperature": cfg.llm_temperature,
            "max_tokens": cfg.llm_max_tokens, "stream": False,
            "messages": [{"role": "system", "content": system},
                         {"role": "user", "content": user}],
        }
        if native:
            payload["response_format"] = {"type": "json_object"}
        try:
            with httpx.Client(timeout=cfg.llm_timeout_seconds, trust_env=False,
                              transport=self.transport) as client:
                response = client.post(
                    "https://api.groq.com/openai/v1/chat/completions" if self.name == "groq" else cfg.relay_endpoint, json=payload,
                    headers={"Authorization": "Bearer " + key} if key else {},
                )
            if not response.is_success:
                raise http_error(response.status_code, response.headers.get("Retry-After", ""))
            body = response.json()
            return reply(body["choices"][0]["message"]["content"], body.get("usage") or {})
        except httpx.TimeoutException:
            raise ProviderError("timeout", True) from None
        except httpx.HTTPError:
            raise ProviderError("connection_failure", True) from None
        except (LookupError, TypeError, AttributeError, ValueError):
            raise ProviderError("invalid_response", True) from None


class GroqProvider(HttpProvider):
    name = "groq"

    def __init__(self, settings: Settings, transport: httpx.BaseTransport | None = None) -> None:
        super().__init__(settings, transport)
        self.model = settings.groq_model
