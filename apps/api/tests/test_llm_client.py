from types import SimpleNamespace
import unittest

from app.clients.llm import (
    ChatMessage,
    LlmClient,
    LlmClientError,
    LlmTimeoutError,
    LlmProviderConfig,
    build_llm_provider_config,
)
from app.config import Settings


class LlmProviderConfigTests(unittest.TestCase):
    def _settings(self, **overrides) -> Settings:
        values = {
            "auth_jwt_secret": "test-suite-secret-0123456789abcdef",
            "api_cors_allowed_origins": "http://localhost:5173",
            "llm_api_key": "sk-test",
        }
        values.update(overrides)
        return Settings(**values)

    def test_sumopod_uses_default_openai_compatible_base_url(self) -> None:
        config = build_llm_provider_config(self._settings(llm_provider="sumopod"))

        self.assertEqual(config.provider, "sumopod")
        self.assertEqual(config.base_url, "https://ai.sumopod.com/v1")
        self.assertEqual(config.model, "gpt-4o-mini")

    def test_custom_provider_requires_base_url(self) -> None:
        with self.assertRaises(LlmClientError):
            build_llm_provider_config(self._settings(llm_provider="custom"))

    def test_provider_base_url_can_be_overridden(self) -> None:
        config = build_llm_provider_config(
            self._settings(
                llm_provider="sumopod",
                llm_base_url="https://llm.example.test/v1",
            )
        )

        self.assertEqual(config.base_url, "https://llm.example.test/v1")

    def test_read_timeout_uses_default_180_seconds(self) -> None:
        config = build_llm_provider_config(self._settings())

        self.assertEqual(config.read_timeout_seconds, 180.0)


class FakeCompletions:
    def __init__(self, response=None) -> None:
        self.last_request = None
        self.response = response or SimpleNamespace(
            choices=[
                SimpleNamespace(
                    message=SimpleNamespace(content="Halo dari LLM test.")
                )
            ]
        )

    def create(self, **kwargs):
        self.last_request = kwargs
        return self.response


class FakeOpenAIClient:
    def __init__(self, response=None) -> None:
        self.completions = FakeCompletions(response=response)
        self.chat = SimpleNamespace(completions=self.completions)


class APITimeoutError(Exception):
    pass


APITimeoutError.__module__ = "openai"


class TimeoutCompletions:
    def create(self, **kwargs):
        raise APITimeoutError("read timed out")


class TimeoutOpenAIClient:
    def __init__(self) -> None:
        self.chat = SimpleNamespace(completions=TimeoutCompletions())


class LlmClientTests(unittest.TestCase):
    def _config(self) -> LlmProviderConfig:
        return LlmProviderConfig(
            provider="sumopod",
            api_key="sk-test",
            base_url="https://ai.sumopod.com/v1",
            model="gpt-4o-mini",
            timeout_seconds=60,
            read_timeout_seconds=180,
            max_retries=2,
            default_max_tokens=512,
            default_temperature=0.7,
        )

    def test_chat_completion_normalizes_messages_and_returns_content(self) -> None:
        fake_client = FakeOpenAIClient()
        llm_client = LlmClient(self._config(), openai_client=fake_client)

        result = llm_client.chat_completion(
            [ChatMessage(role="user", content="Say hello")],
            max_tokens=150,
        )

        self.assertEqual(result.content, "Halo dari LLM test.")
        self.assertEqual(result.provider, "sumopod")
        self.assertEqual(fake_client.completions.last_request["model"], "gpt-4o-mini")
        self.assertEqual(fake_client.completions.last_request["max_tokens"], 150)
        self.assertEqual(
            fake_client.completions.last_request["messages"],
            [{"role": "user", "content": "Say hello"}],
        )

    def test_chat_completion_rejects_newline_only_content(self) -> None:
        response = SimpleNamespace(
            choices=[
                SimpleNamespace(
                    message=SimpleNamespace(content="\n"),
                    finish_reason="stop",
                )
            ],
            usage=SimpleNamespace(prompt_tokens=10, completion_tokens=1),
        )
        llm_client = LlmClient(self._config(), openai_client=FakeOpenAIClient(response=response))

        with self.assertRaises(LlmClientError) as context:
            llm_client.chat_completion([ChatMessage(role="user", content="Say hello")])

        self.assertIn("empty response", str(context.exception))

    def test_chat_completion_rejects_empty_content(self) -> None:
        response = SimpleNamespace(
            choices=[
                SimpleNamespace(
                    message=SimpleNamespace(content=""),
                    finish_reason="stop",
                )
            ]
        )
        llm_client = LlmClient(self._config(), openai_client=FakeOpenAIClient(response=response))

        with self.assertRaises(LlmClientError):
            llm_client.chat_completion([ChatMessage(role="user", content="Say hello")])

    def test_chat_completion_rejects_reasoning_only_response(self) -> None:
        response = SimpleNamespace(
            choices=[
                SimpleNamespace(
                    message=SimpleNamespace(content="\n", reasoning_content="internal reasoning"),
                    finish_reason="stop",
                )
            ]
        )
        llm_client = LlmClient(self._config(), openai_client=FakeOpenAIClient(response=response))

        with self.assertRaises(LlmClientError) as context:
            llm_client.chat_completion([ChatMessage(role="user", content="Say hello")])

        self.assertIn("reasoning_only=True", str(context.exception))

    def test_chat_completion_rejects_length_finished_empty_content(self) -> None:
        response = SimpleNamespace(
            choices=[
                SimpleNamespace(
                    message=SimpleNamespace(content="\n"),
                    finish_reason="length",
                )
            ]
        )
        llm_client = LlmClient(self._config(), openai_client=FakeOpenAIClient(response=response))

        with self.assertRaises(LlmClientError) as context:
            llm_client.chat_completion([ChatMessage(role="user", content="Say hello")])

        self.assertIn("finish_reason=length", str(context.exception))

    def test_chat_completion_rejects_invalid_role(self) -> None:
        llm_client = LlmClient(self._config(), openai_client=FakeOpenAIClient())

        with self.assertRaises(LlmClientError):
            llm_client.chat_completion([{"role": "developer", "content": "Nope"}])

    def test_chat_completion_maps_openai_timeout(self) -> None:
        llm_client = LlmClient(self._config(), openai_client=TimeoutOpenAIClient())

        with self.assertRaises(LlmTimeoutError) as context:
            llm_client.chat_completion([ChatMessage(role="user", content="Say hello")])

        self.assertEqual(context.exception.timeout_seconds, 180)
        self.assertIn("timed out", str(context.exception))
