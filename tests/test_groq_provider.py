import json
from unittest import TestCase

import httpx
from pydantic import SecretStr

from app.config import Settings
from app.llm.provider_factory import create_provider
from app.llm.providers import ProviderError


class GroqProviderTests(TestCase):
    def test_request_and_usage(self):
        def handle(request):
            self.assertEqual(str(request.url), "https://api.groq.com/openai/v1/chat/completions")
            self.assertEqual(request.headers["authorization"], "Bearer synthetic-key")
            data = json.loads(request.content)
            self.assertEqual(data["model"], "llama-3.3-70b-versatile")
            self.assertEqual(data["response_format"]["type"], "json_object")
            return httpx.Response(200, json={"choices": [{"message": {"content": "{}"}}],
                                             "usage": {"prompt_tokens": 3, "completion_tokens": 2}})
        settings = Settings(llm_provider="groq", groq_api_key=SecretStr("synthetic-key"))
        provider = create_provider(settings, httpx.MockTransport(handle))
        result = provider.infer("JSON", "test", native=True)
        self.assertEqual((provider.name, result.content, result.input_tokens, result.output_tokens),
                         ("groq", "{}", 3, 2))

    def test_missing_key_and_auth_failure_are_permanent(self):
        provider = create_provider(Settings(llm_provider="groq"))
        with self.assertRaises(ProviderError) as error:
            provider.infer("JSON", "test", native=True)
        self.assertEqual((error.exception.code, error.exception.retry), ("missing_credentials", False))
        settings = Settings(llm_provider="groq", groq_api_key=SecretStr("synthetic"))
        provider = create_provider(settings, httpx.MockTransport(lambda _: httpx.Response(401)))
        with self.assertRaises(ProviderError) as error:
            provider.infer("JSON", "test", native=True)
        self.assertEqual((error.exception.code, error.exception.retry), ("authentication_failed", False))
