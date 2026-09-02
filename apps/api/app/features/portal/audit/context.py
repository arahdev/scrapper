from __future__ import annotations

from contextvars import ContextVar
from dataclasses import dataclass
from typing import Any


@dataclass
class PortalAuditContext:
    result_count: int | None = None


_current_context: ContextVar[PortalAuditContext | None] = ContextVar(
    "portal_audit_context",
    default=None,
)


def set_current_context(context: PortalAuditContext | None):
    return _current_context.set(context)


def reset_current_context(token: object) -> None:
    _current_context.reset(token)


def get_current_context() -> PortalAuditContext | None:
    return _current_context.get()


def set_result_count(result_count: int | None) -> None:
    context = get_current_context()
    if context is not None:
        context.result_count = result_count


def capture_success_response(data: Any) -> None:
    context = get_current_context()
    if context is None:
        return
    context.result_count = infer_result_count(data)


def infer_result_count(data: Any) -> int | None:
    if data is None:
        return 0
    if isinstance(data, list):
        return len(data)
    if isinstance(data, dict):
        items = data.get("items")
        if isinstance(items, list):
            return len(items)
        return 1

    items = getattr(data, "items", None)
    if isinstance(items, list):
        return len(items)
    return 1
