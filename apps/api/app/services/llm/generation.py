from __future__ import annotations

from collections.abc import Iterable

from app.clients.llm import ChatMessage, LlmChatResult, LlmClient


def generate_chat_completion(
    messages: Iterable[ChatMessage | dict[str, str]],
    *,
    model: str | None = None,
    max_tokens: int | None = None,
    temperature: float | None = None,
    client: LlmClient | None = None,
) -> LlmChatResult:
    llm_client = client or LlmClient.from_settings()
    return llm_client.chat_completion(
        messages,
        model=model,
        max_tokens=max_tokens,
        temperature=temperature,
    )
