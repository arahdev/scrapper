from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Iterable, Literal

from app.config import Settings, settings

if TYPE_CHECKING:
    from openai import OpenAI


ChatRole = Literal["system", "user", "assistant", "tool"]


OPENAI_COMPATIBLE_BASE_URLS: dict[str, str | None] = {
    "sumopod": "https://ai.sumopod.com/v1",
    "openrouter": "https://openrouter.ai/api/v1",
    "openai": None,
}


@dataclass(frozen=True)
class ChatMessage:
    role: ChatRole
    content: str

    def to_openai_message(self) -> dict[str, str]:
        return {"role": self.role, "content": self.content}


@dataclass(frozen=True)
class LlmProviderConfig:
    provider: str
    api_key: str
    base_url: str | None
    model: str
    timeout_seconds: float
    max_retries: int
    default_max_tokens: int
    default_temperature: float


@dataclass(frozen=True)
class LlmChatResult:
    content: str
    model: str
    provider: str
    raw: Any


class LlmClientError(Exception):
    pass


def build_llm_provider_config(app_settings: Settings = settings) -> LlmProviderConfig:
    provider = app_settings.llm_provider.strip().lower()
    base_url = app_settings.llm_base_url.strip() or OPENAI_COMPATIBLE_BASE_URLS.get(provider)
    api_key = app_settings.llm_api_key.strip()
    model = app_settings.llm_model.strip()

    if not provider:
        raise LlmClientError("LLM_PROVIDER wajib diisi.")
    if not api_key:
        raise LlmClientError("LLM_API_KEY wajib diisi sebelum memakai fitur LLM.")
    if provider != "openai" and not base_url:
        raise LlmClientError(
            f"LLM_BASE_URL wajib diisi untuk provider '{provider}' yang belum punya preset."
        )
    if not model:
        raise LlmClientError("LLM_MODEL wajib diisi.")

    return LlmProviderConfig(
        provider=provider,
        api_key=api_key,
        base_url=base_url,
        model=model,
        timeout_seconds=app_settings.llm_request_timeout_seconds,
        max_retries=app_settings.llm_max_retries,
        default_max_tokens=app_settings.llm_default_max_tokens,
        default_temperature=app_settings.llm_default_temperature,
    )


class LlmClient:
    def __init__(
        self,
        config: LlmProviderConfig,
        *,
        openai_client: "OpenAI | None" = None,
    ) -> None:
        self.config = config
        self._client = openai_client or _create_openai_client(config)

    @classmethod
    def from_settings(cls, app_settings: Settings = settings) -> "LlmClient":
        return cls(build_llm_provider_config(app_settings))

    def chat_completion(
        self,
        messages: Iterable[ChatMessage | dict[str, str]],
        *,
        model: str | None = None,
        max_tokens: int | None = None,
        temperature: float | None = None,
    ) -> LlmChatResult:
        request_messages = [_normalize_message(message) for message in messages]
        selected_model = model or self.config.model

        try:
            response = self._client.chat.completions.create(
                model=selected_model,
                messages=request_messages,
                max_tokens=max_tokens or self.config.default_max_tokens,
                temperature=(
                    temperature
                    if temperature is not None
                    else self.config.default_temperature
                ),
            )
        except Exception as exc:
            if _is_openai_exception(exc):
                raise LlmClientError(f"LLM provider request failed: {exc}") from exc
            raise

        content = response.choices[0].message.content
        if not content:
            raise LlmClientError("LLM provider returned an empty response.")

        return LlmChatResult(
            content=content,
            model=selected_model,
            provider=self.config.provider,
            raw=response,
        )


def _normalize_message(message: ChatMessage | dict[str, str]) -> dict[str, str]:
    if isinstance(message, ChatMessage):
        return message.to_openai_message()

    role = str(message.get("role") or "").strip()
    content = str(message.get("content") or "")
    if role not in {"system", "user", "assistant", "tool"}:
        raise LlmClientError(f"Invalid LLM message role: {role or '<empty>'}")
    if not content:
        raise LlmClientError("LLM message content tidak boleh kosong.")
    return {"role": role, "content": content}


def _create_openai_client(config: LlmProviderConfig) -> "OpenAI":
    try:
        from openai import OpenAI
    except ImportError as exc:
        raise LlmClientError(
            "Package 'openai' belum ter-install. Jalankan install dependency apps/api dulu."
        ) from exc

    return OpenAI(
        api_key=config.api_key,
        base_url=config.base_url,
        timeout=config.timeout_seconds,
        max_retries=config.max_retries,
    )


def _is_openai_exception(exc: Exception) -> bool:
    return exc.__class__.__module__.split(".", maxsplit=1)[0] == "openai"
