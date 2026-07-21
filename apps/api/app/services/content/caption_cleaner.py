from __future__ import annotations

import re
import unicodedata
from typing import Any

MAX_PARAGRAPHS = 3
MAX_CHARACTERS = 1_500

_URL_RE = re.compile(
    r"""(?ix)
    \b(?:https?://|www\.)\S+
    |
    (?<![@\w.-])[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?
    (?:\.[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?)+
    (?:/[^\s]*)?
    """
)
_MENTION_MARK_RE = re.compile(r"(?<![\w.])@(?=[A-Za-z0-9_.]{1,30}\b)")
_HASHTAG_RE = re.compile(r"(?<![\w&])#[^\s#@]+")
_LINE_BREAK_RE = re.compile(r"\r\n?|\u2028|\u2029")
_HORIZONTAL_SPACE_RE = re.compile(r"[^\S\n]+")
_PARAGRAPH_GAP_RE = re.compile(r"\n{2,}")
_TRAILING_SEPARATOR_RE = re.compile(r"[ \t,;:|/\\-]+$")
_LEADING_SEPARATOR_RE = re.compile(r"^[ \t,;:|/\\-]+")

_BOILERPLATE_LINE_RE = re.compile(
    r"""(?ix)
    ^
    (?:
        (?:link|klik|click)\s+(?:di\s+)?(?:bio|profile)
        |(?:follow|ikuti)\s+(?:for\s+more|untuk\s+(?:info|konten)\s+(?:lainnya|selanjutnya))
        |(?:tag|mention)\s+(?:teman|friend|someone)
        |(?:like|comment|share|save|subscribe)\s*(?:and|&|,|\+)?\s*
          (?:like|comment|share|save|subscribe)?\s*(?:if\s+you\s+agree|for\s+more)?
        |(?:dm|hubungi|contact)\s+(?:for|untuk)\s+(?:order|booking|collab|kerja\s*sama|info)
        |(?:available|tersedia)\s+(?:on|di)\s+(?:link\s+)?bio
        |(?:source|sumber)\s*:
    )
    [\s.!?]*$
    """
)


def clean_caption(value: Any) -> str | None:
    caption_raw = "" if value is None else str(value)
    if not caption_raw:
        return None

    text = unicodedata.normalize("NFKC", caption_raw)
    text = _remove_invisible_and_control_characters(text)
    text = _normalize_line_breaks(text)
    text = _URL_RE.sub(" ", text)
    text = _MENTION_MARK_RE.sub("", text)
    text = _HASHTAG_RE.sub(" ", text)
    text = _remove_clear_boilerplate_lines(text)

    paragraphs = _to_paragraphs(text)
    paragraphs = _deduplicate_paragraphs(paragraphs)
    paragraphs = paragraphs[:MAX_PARAGRAPHS]

    caption_cleaned = "\n".join(paragraphs)
    caption_cleaned = _normalize_whitespace(caption_cleaned)
    caption_cleaned = _limit_characters(caption_cleaned, MAX_CHARACTERS)
    return caption_cleaned or None


def _remove_invisible_and_control_characters(text: str) -> str:
    cleaned: list[str] = []
    for character in text:
        if character in {"\n", "\r", "\t"}:
            cleaned.append(character)
            continue
        if unicodedata.category(character) in {"Cc", "Cf"}:
            continue
        cleaned.append(character)
    return "".join(cleaned)


def _normalize_line_breaks(text: str) -> str:
    text = _LINE_BREAK_RE.sub("\n", text)
    lines = [_normalize_whitespace(line) for line in text.split("\n")]
    return "\n".join(lines)


def _to_paragraphs(text: str) -> list[str]:
    normalized = _PARAGRAPH_GAP_RE.sub("\n\n", text)
    paragraphs: list[str] = []
    for block in normalized.split("\n\n"):
        paragraph = " ".join(line.strip() for line in block.split("\n") if line.strip())
        paragraph = _strip_orphaned_punctuation(_normalize_whitespace(paragraph))
        if paragraph:
            paragraphs.append(paragraph)
    return paragraphs


def _remove_clear_boilerplate_lines(text: str) -> str:
    cleaned_lines: list[str] = []
    for line in text.split("\n"):
        cleaned_line = _strip_orphaned_punctuation(_normalize_whitespace(line))
        if cleaned_line and _BOILERPLATE_LINE_RE.match(cleaned_line):
            continue
        cleaned_lines.append(line)
    return "\n".join(cleaned_lines)


def _deduplicate_paragraphs(paragraphs: list[str]) -> list[str]:
    seen: set[str] = set()
    unique_paragraphs: list[str] = []
    for paragraph in paragraphs:
        fingerprint = _paragraph_fingerprint(paragraph)
        if not fingerprint or fingerprint in seen:
            continue
        seen.add(fingerprint)
        unique_paragraphs.append(paragraph)
    return unique_paragraphs


def _paragraph_fingerprint(paragraph: str) -> str:
    return re.sub(r"\W+", "", paragraph.casefold())


def _normalize_whitespace(text: str) -> str:
    text = _HORIZONTAL_SPACE_RE.sub(" ", text)
    text = re.sub(r" *\n *", "\n", text)
    text = _PARAGRAPH_GAP_RE.sub("\n", text)
    return text.strip()


def _strip_orphaned_punctuation(text: str) -> str:
    text = _LEADING_SEPARATOR_RE.sub("", text)
    text = _TRAILING_SEPARATOR_RE.sub("", text)
    return text.strip()


def _limit_characters(text: str, max_characters: int) -> str:
    if len(text) <= max_characters:
        return text

    truncated = text[:max_characters].rstrip()
    paragraph_boundary = truncated.rfind("\n")
    if paragraph_boundary > 0:
        return truncated[:paragraph_boundary].rstrip()

    word_boundary = truncated.rfind(" ")
    if word_boundary > 0:
        return truncated[:word_boundary].rstrip()
    return truncated
