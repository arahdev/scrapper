from __future__ import annotations

import unicodedata
from typing import Literal

try:  # pragma: no cover - covered when optional dependency is installed.
    import emoji
except ImportError:  # pragma: no cover - exercised indirectly by fallback tests.
    emoji = None


CommentTextClass = Literal["TEXT", "TEXT_WITH_EMOJI", "EMOJI_ONLY", "INVALID"]
PROCESSABLE_COMMENT_CLASSES: set[CommentTextClass] = {"TEXT", "TEXT_WITH_EMOJI"}


def has_text_content(text: str) -> bool:
    return any(unicodedata.category(char)[0] in {"L", "N"} for char in text)


def has_emoji(text: str) -> bool:
    if emoji is not None:
        return bool(emoji.emoji_list(text))
    return any(_is_emoji_codepoint(char) for char in text)


def classify_comment(value: str | None) -> CommentTextClass:
    text = (value or "").strip()
    if not text:
        return "INVALID"

    contains_text = has_text_content(text)
    contains_emoji = has_emoji(text)

    if contains_text and contains_emoji:
        return "TEXT_WITH_EMOJI"
    if contains_text:
        return "TEXT"
    if contains_emoji:
        return "EMOJI_ONLY"
    return "INVALID"


def _is_emoji_codepoint(char: str) -> bool:
    codepoint = ord(char)
    return (
        0x1F000 <= codepoint <= 0x1FAFF
        or 0x2600 <= codepoint <= 0x27BF
        or 0xFE00 <= codepoint <= 0xFE0F
        or 0x1F3FB <= codepoint <= 0x1F3FF
        or codepoint in {0x200D, 0x20E3}
    )
