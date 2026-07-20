from types import SimpleNamespace
import unittest

from app.clients.llm import (
    ChatMessage,
    LlmClient,
    LlmClientError,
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


class FakeCompletions:
    def __init__(self) -> None:
        self.last_request = None

    def create(self, **kwargs):
        self.last_request = kwargs
        return SimpleNamespace(
            choices=[
                SimpleNamespace(
                    message=SimpleNamespace(content="Halo dari LLM test.")
                )
            ]
        )


class FakeOpenAIClient:
    def __init__(self) -> None:
        self.completions = FakeCompletions()
        self.chat = SimpleNamespace(completions=self.completions)


class LlmClientTests(unittest.TestCase):
    def test_chat_completion_normalizes_messages_and_returns_content(self) -> None:
        config = LlmProviderConfig(
            provider="sumopod",
            api_key="sk-test",
            base_url="https://ai.sumopod.com/v1",
            model="gpt-4o-mini",
            timeout_seconds=60,
            max_retries=2,
            default_max_tokens=512,
            default_temperature=0.7,
        )
        fake_client = FakeOpenAIClient()
        llm_client = LlmClient(config, openai_client=fake_client)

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

    def test_chat_completion_rejects_invalid_role(self) -> None:
        config = LlmProviderConfig(
            provider="sumopod",
            api_key="sk-test",
            base_url="https://ai.sumopod.com/v1",
            model="gpt-4o-mini",
            timeout_seconds=60,
            max_retries=2,
            default_max_tokens=512,
            default_temperature=0.7,
        )
        llm_client = LlmClient(config, openai_client=FakeOpenAIClient())

        with self.assertRaises(LlmClientError):
            llm_client.chat_completion([{"role": "developer", "content": "Nope"}])
