from __future__ import annotations

from datetime import UTC, date, datetime
from typing import Any, Mapping

from fastapi import Request

from app.features.portal.audit.context import PortalAuditContext
from app.features.portal.audit.models import PortalAuditEvent

ALLOWED_QUERY_PARAMS = {
    "date_from",
    "date_to",
    "start_date",
    "end_date",
    "page",
    "page_size",
    "limit",
    "platform",
    "topic",
    "region",
    "include_history",
    "search",
    "status",
    "sort",
    "level",
}

SEARCH_MAX_LENGTH = 120
USER_AGENT_MAX_LENGTH = 512
REQUEST_ID_MAX_LENGTH = 128


def sanitize_query_params(params: Mapping[str, str]) -> dict[str, Any]:
    sanitized: dict[str, Any] = {}
    for key in sorted(ALLOWED_QUERY_PARAMS):
        if key not in params:
            continue
        value = str(params[key])
        if key == "search":
            value = value[:SEARCH_MAX_LENGTH]
        sanitized[key] = value

    if "date_from" not in sanitized and "start_date" in sanitized:
        sanitized["date_from"] = sanitized["start_date"]
    if "date_to" not in sanitized and "end_date" in sanitized:
        sanitized["date_to"] = sanitized["end_date"]
    return sanitized


def build_portal_audit_event(
    request: Request,
    *,
    context: PortalAuditContext,
    response_status: int,
    duration_ms: int,
) -> PortalAuditEvent:
    params = sanitize_query_params(request.query_params)
    path_params = request.path_params
    resource_type, resource_id = _extract_resource(path_params)
    date_from = _first_present(params, ("date_from", "start_date"))
    date_to = _first_present(params, ("date_to", "end_date"))

    return PortalAuditEvent(
        timestamp=datetime.now(UTC),
        user_id=_extract_user_id(request),
        client_ip=_extract_client_ip(request),
        method=request.method,
        endpoint=_normalize_endpoint(request),
        path=request.url.path,
        response_status=response_status,
        duration_ms=duration_ms,
        result_count=context.result_count,
        resource_type=resource_type,
        resource_id=resource_id,
        page=_to_int(params.get("page")),
        page_size=_to_int(params.get("page_size")),
        date_from=date_from,
        date_to=date_to,
        requested_range_days=_date_range_days(date_from, date_to),
        platform=_to_optional_str(params.get("platform")),
        topic=_to_optional_str(params.get("topic") or path_params.get("topic")),
        region=_to_optional_str(params.get("region") or path_params.get("region_code")),
        include_history=_to_bool(params.get("include_history")),
        query_params=params,
        user_agent=_truncate_header(request.headers.get("user-agent"), USER_AGENT_MAX_LENGTH),
        request_id=_truncate_header(
            request.headers.get("x-request-id") or request.headers.get("x-correlation-id"),
            REQUEST_ID_MAX_LENGTH,
        ),
    )


def _extract_user_id(request: Request) -> str | None:
    user_id = getattr(request.state, "portal_user_id", None)
    return str(user_id) if user_id else None


def _extract_client_ip(request: Request) -> str | None:
    if request.client is None:
        return None
    return request.client.host


def _normalize_endpoint(request: Request) -> str:
    route = request.scope.get("route")
    route_path = getattr(route, "path", None)
    return str(route_path or request.url.path)


def _extract_resource(path_params: Mapping[str, Any]) -> tuple[str | None, str | None]:
    for name, resource_type in (
        ("issue_id", "issue"),
        ("content_id", "content"),
        ("region_code", "geo_region"),
        ("topic", "topic"),
    ):
        value = path_params.get(name)
        if value is not None:
            return resource_type, str(value)
    return None, None


def _first_present(params: Mapping[str, Any], keys: tuple[str, ...]) -> str | None:
    for key in keys:
        value = params.get(key)
        if value:
            return str(value)
    return None


def _to_optional_str(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def _to_int(value: Any) -> int | None:
    try:
        return int(value) if value is not None else None
    except (TypeError, ValueError):
        return None


def _to_bool(value: Any) -> bool | None:
    if value is None:
        return None
    normalized = str(value).strip().lower()
    if normalized in {"1", "true", "yes", "on"}:
        return True
    if normalized in {"0", "false", "no", "off"}:
        return False
    return None


def _date_range_days(date_from: str | None, date_to: str | None) -> int | None:
    if not date_from or not date_to:
        return None
    try:
        start = date.fromisoformat(date_from)
        end = date.fromisoformat(date_to)
    except ValueError:
        return None
    if end < start:
        return None
    return (end - start).days + 1


def _truncate_header(value: str | None, max_length: int) -> str | None:
    if not value:
        return None
    return value[:max_length]
