from __future__ import annotations

from typing import Any

USERNAME_FIELD_NAMES = frozenset({"author_username", "username"})


def mask_username(username: str | None) -> str:
    trimmed = username.strip() if username else ""
    if not trimmed:
        return "-"
    if _is_masked_username(trimmed):
        return trimmed

    if len(trimmed) <= 2:
        return f"{trimmed[:1]}***"
    if len(trimmed) == 3:
        return f"{trimmed[:1]}***{trimmed[-1:]}"

    return f"{trimmed[:3]}***{trimmed[-2:]}"


def mask_username_fields(payload: Any) -> Any:
    if isinstance(payload, dict):
        return {
            key: mask_username(value)
            if key in USERNAME_FIELD_NAMES and isinstance(value, (str, type(None)))
            else mask_username_fields(value)
            for key, value in payload.items()
        }
    if isinstance(payload, list):
        return [mask_username_fields(item) for item in payload]
    return payload


def _is_masked_username(username: str) -> bool:
    parts = username.split("***")
    if len(parts) != 2:
        return False
    prefix, suffix = parts
    return 1 <= len(prefix) <= 3 and len(suffix) <= 2 and "*" not in prefix and "*" not in suffix
