from __future__ import annotations

import json
import logging
import time
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Iterable, Literal

from app.config import Settings, settings

if TYPE_CHECKING:
    from openai import OpenAI

logger = logging.getLogger(__name__)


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
    read_timeout_seconds: float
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
    def __init__(
        self,
        message: str,
        *,
        finish_reason: str | None = None,
        content: str | None = None,
        content_is_empty: bool = False,
        reasoning_only: bool = False,
        token_counts: dict[str, int | None] | None = None,
    ) -> None:
        super().__init__(message)
        self.finish_reason = finish_reason
        self.content = content
        self.content_is_empty = content_is_empty
        self.reasoning_only = reasoning_only
        self.token_counts = token_counts or {
            "input_token_count": None,
            "output_token_count": None,
        }


class LlmTimeoutError(LlmClientError):
    def __init__(self, message: str, *, timeout_seconds: float | None = None) -> None:
        super().__init__(message)
        self.timeout_seconds = timeout_seconds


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
        read_timeout_seconds=app_settings.llm_read_timeout_seconds,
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
        response_format: dict[str, Any] | None = None,
        stop: str | list[str] | None = None,
        provider_options: dict[str, Any] | None = None,
    ) -> LlmChatResult:
        request_messages = [_normalize_message(message) for message in messages]
        selected_model = model or self.config.model
        request_payload: dict[str, Any] = {
            "model": selected_model,
            "messages": request_messages,
            "max_tokens": max_tokens or self.config.default_max_tokens,
            "temperature": (
                temperature
                if temperature is not None
                else self.config.default_temperature
            ),
        }
        if response_format is not None:
            request_payload["response_format"] = response_format
        if stop is not None:
            request_payload["stop"] = stop
        if provider_options:
            request_payload.update(provider_options)
        logger.warning(
            "LLM request: provider=%s model=%s max_tokens=%s temperature=%s response_format=%s stop=%r provider_options=%s",
            self.config.provider,
            selected_model,
            request_payload["max_tokens"],
            request_payload["temperature"],
            response_format,
            stop,
            provider_options,
        )
        logger.warning(
            "LLM request reasoning payload: provider=%s model=%s reasoning_payload=%s",
            self.config.provider,
            selected_model,
            _extract_reasoning_request_payload(request_payload),
        )

        started_at = time.monotonic()
        try:
            response = self._client.chat.completions.create(**request_payload)
        except Exception as exc:
            duration_seconds = time.monotonic() - started_at
            if _is_openai_timeout_exception(exc):
                raise LlmTimeoutError(
                    f"LLM provider timed out after {self.config.read_timeout_seconds} seconds: {exc}",
                    timeout_seconds=self.config.read_timeout_seconds,
                ) from exc
            if _is_openai_exception(exc):
                raise LlmClientError(f"LLM provider request failed: {exc}") from exc
            raise
        duration_seconds = time.monotonic() - started_at

        first_choice = _extract_first_choice(response)
        message = _extract_choice_message(first_choice)
        finish_reason = _extract_finish_reason(response)
        usage = _extract_usage(response)
        if settings.llm_log_payloads:
            logger.warning(
                "LLM raw response: provider=%s model=%s duration_seconds=%.3f body=%s",
                self.config.provider,
                selected_model,
                duration_seconds,
                _truncate_log_text(_safe_raw_response_dump(response)),
            )
            logger.warning(
                "LLM response choice: provider=%s model=%s message=%r finish_reason=%s usage=%s reasoning_content=%r tool_calls=%r",
                self.config.provider,
                selected_model,
                message,
                finish_reason,
                usage,
                _extract_reasoning_content(message),
                _extract_tool_calls(message),
            )
        else:
            logger.warning(
                "LLM response received: provider=%s model=%s duration_seconds=%.3f finish_reason=%s usage=%s",
                self.config.provider,
                selected_model,
                duration_seconds,
                finish_reason,
                usage,
            )

        content = _extract_chat_response_content(response)
        reasoning_only = bool(_extract_reasoning_content(message)) and not bool(content.strip())
        token_counts = _extract_token_counts_from_usage(usage)
        if not content.strip():
            raise LlmClientError(
                "LLM provider returned an empty response "
                f"(finish_reason={finish_reason}, reasoning_only={reasoning_only}).",
                finish_reason=finish_reason,
                content=content,
                content_is_empty=True,
                reasoning_only=reasoning_only,
                token_counts=token_counts,
            )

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


def _extract_chat_response_content(response: Any) -> str:
    choices = _extract_choices(response)
    if not choices:
        return ""

    message = _extract_choice_message(choices[0])
    content = _extract_message_field(message, "content")
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts: list[str] = []
        for item in content:
            if isinstance(item, str):
                parts.append(item)
            elif isinstance(item, dict):
                text = item.get("text") or item.get("content")
                if isinstance(text, str):
                    parts.append(text)
        return "".join(parts)
    return str(content or "")


def _extract_choices(response: Any) -> Any:
    choices = getattr(response, "choices", None)
    if not choices and isinstance(response, dict):
        choices = response.get("choices")
    return choices


def _extract_first_choice(response: Any) -> Any:
    choices = _extract_choices(response)
    if not choices:
        return None
    return choices[0]


def _extract_choice_message(choice: Any) -> Any:
    if choice is None:
        return None
    message = getattr(choice, "message", None)
    if message is None and isinstance(choice, dict):
        message = choice.get("message")
    return message


def _extract_message_field(message: Any, field: str) -> Any:
    if message is None:
        return None
    value = getattr(message, field, None)
    if value is None and isinstance(message, dict):
        value = message.get(field)
    return value


def _extract_reasoning_content(message: Any) -> Any:
    return _extract_message_field(message, "reasoning_content")


def _extract_reasoning_request_payload(payload: dict[str, Any]) -> dict[str, Any]:
    keys = (
        "extra_body",
        "reasoning",
        "reasoning_effort",
        "enable_thinking",
        "thinking",
    )
    return {key: payload[key] for key in keys if key in payload}


def _extract_tool_calls(message: Any) -> Any:
    return _extract_message_field(message, "tool_calls")


def _extract_finish_reason(response: Any) -> Any:
    first_choice = _extract_first_choice(response)
    if first_choice is None:
        return None
    value = getattr(first_choice, "finish_reason", None)
    if value is None and isinstance(first_choice, dict):
        value = first_choice.get("finish_reason")
    return value


def _extract_usage(response: Any) -> dict[str, Any] | None:
    usage = getattr(response, "usage", None)
    if usage is None and isinstance(response, dict):
        usage = response.get("usage")
    if usage is None:
        return None
    if isinstance(usage, dict):
        return usage
    return {
        "prompt_tokens": getattr(usage, "prompt_tokens", None) or getattr(usage, "input_tokens", None),
        "completion_tokens": getattr(usage, "completion_tokens", None) or getattr(usage, "output_tokens", None),
        "total_tokens": getattr(usage, "total_tokens", None),
        "reasoning_tokens": getattr(usage, "reasoning_tokens", None),
    }


def _extract_token_counts_from_usage(usage: dict[str, Any] | None) -> dict[str, int | None]:
    if not usage:
        return {"input_token_count": None, "output_token_count": None}
    return {
        "input_token_count": usage.get("prompt_tokens") or usage.get("input_tokens"),
        "output_token_count": usage.get("completion_tokens") or usage.get("output_tokens"),
    }


def _safe_raw_response_dump(response: Any) -> str:
    if hasattr(response, "model_dump_json"):
        try:
            return response.model_dump_json()
        except Exception:
            pass
    if hasattr(response, "model_dump"):
        try:
            return json.dumps(response.model_dump(), ensure_ascii=False, default=str)
        except Exception:
            pass
    if isinstance(response, dict):
        return json.dumps(response, ensure_ascii=False, default=str)
    return repr(response)


def _truncate_log_text(text: str, *, limit: int = 12_000) -> str:
    if len(text) <= limit:
        return text
    return f"{text[:limit]}...[truncated {len(text) - limit} chars]"


def _create_openai_client(config: LlmProviderConfig) -> "OpenAI":
    try:
        from openai import OpenAI
        import httpx
    except ImportError as exc:
        raise LlmClientError(
            "Package 'openai' atau 'httpx' belum ter-install. Jalankan install dependency apps/api dulu."
        ) from exc

    return OpenAI(
        api_key=config.api_key,
        base_url=config.base_url,
        timeout=httpx.Timeout(
            timeout=config.timeout_seconds,
            connect=config.timeout_seconds,
            read=config.read_timeout_seconds,
            write=config.timeout_seconds,
            pool=config.timeout_seconds,
        ),
        max_retries=0,
    )


def _is_openai_timeout_exception(exc: Exception) -> bool:
    return _is_openai_exception(exc) and exc.__class__.__name__ == "APITimeoutError"


def _is_openai_exception(exc: Exception) -> bool:
    return exc.__class__.__module__.split(".", maxsplit=1)[0] == "openai"
