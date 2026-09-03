from __future__ import annotations

import inspect
import logging
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from typing import Any, Literal
from uuid import UUID

from fastapi import HTTPException, Request

from app.config import settings
from app.features.portal.audit.models import PortalSecurityEvent
from app.features.portal.rate_limit.policies import normalized_endpoint_from_request

logger = logging.getLogger(__name__)

ViolationType = Literal[
    "QUERY_LIMIT_EXCEEDED",
    "DATE_RANGE_EXCEEDED",
    "DEEP_PAGINATION_REJECTED",
]


@dataclass(frozen=True)
class QueryLimitViolation:
    violation_type: ViolationType
    message: str
    requested_value: Any
    allowed_value: Any


def enforce_portal_query_limits(request: Request, user_id: UUID) -> None:
    violation = _detect_query_limit_violation(request)
    if violation is None:
        return

    _record_query_limit_violation(request=request, user_id=user_id, violation=violation)
    raise HTTPException(
        status_code=422,
        detail={
            "message": violation.message,
            "errors": [
                {
                    "field": None,
                    "message": violation.message,
                    "code": violation.violation_type,
                }
            ],
        },
    )


def _detect_query_limit_violation(request: Request) -> QueryLimitViolation | None:
    page_size_violation = _page_size_violation(request)
    if page_size_violation is not None:
        return page_size_violation

    limit_violation = _limit_violation(request)
    if limit_violation is not None:
        return limit_violation

    date_violation = _date_range_violation(request)
    if date_violation is not None:
        return date_violation

    return _deep_pagination_violation(request)


def _page_size_violation(request: Request) -> QueryLimitViolation | None:
    page_size = _int_query_param(request, "page_size")
    if page_size is None:
        return None
    max_page_size = _max_page_size_for_endpoint(normalized_endpoint_from_request(request))
    if page_size > max_page_size:
        return QueryLimitViolation(
            violation_type="QUERY_LIMIT_EXCEEDED",
            message=f"page_size must be <= {max_page_size}.",
            requested_value=page_size,
            allowed_value=max_page_size,
        )
    return None


def _limit_violation(request: Request) -> QueryLimitViolation | None:
    max_limit = _max_limit_for_endpoint(normalized_endpoint_from_request(request))
    for param_name in ("limit", "subtopic_limit", "issue_limit"):
        value = _int_query_param(request, param_name)
        if value is not None and value > max_limit:
            return QueryLimitViolation(
                violation_type="QUERY_LIMIT_EXCEEDED",
                message=f"{param_name} must be <= {max_limit}.",
                requested_value={param_name: value},
                allowed_value=max_limit,
            )
    return None


def _date_range_violation(request: Request) -> QueryLimitViolation | None:
    date_from, date_to = _date_range_from_request(request)
    if date_from is None and date_to is None:
        return None
    if date_from is None or date_to is None:
        today = datetime.now(UTC).date()
        effective_to = date_to or today
        effective_from = date_from or (effective_to - timedelta(days=settings.portal_default_date_range_days - 1))
    else:
        effective_from = date_from
        effective_to = date_to

    if effective_from > effective_to:
        return QueryLimitViolation(
            violation_type="DATE_RANGE_EXCEEDED",
            message="date_from tidak boleh lebih besar dari date_to.",
            requested_value={"date_from": effective_from.isoformat(), "date_to": effective_to.isoformat()},
            allowed_value=f"{settings.portal_max_date_range_days} days",
        )

    range_days = (effective_to - effective_from).days + 1
    if range_days > settings.portal_max_date_range_days:
        return QueryLimitViolation(
            violation_type="DATE_RANGE_EXCEEDED",
            message=(
                "requested date range exceeds maximum allowed range of "
                f"{settings.portal_max_date_range_days} days."
            ),
            requested_value={
                "date_from": effective_from.isoformat(),
                "date_to": effective_to.isoformat(),
                "range_days": range_days,
            },
            allowed_value=f"{settings.portal_max_date_range_days} days",
        )
    return None


def _deep_pagination_violation(request: Request) -> QueryLimitViolation | None:
    page = _int_query_param(request, "page")
    if page is None:
        return None
    effective_page = max(1, page)
    effective_page_size = _effective_page_size(request)
    offset = (effective_page - 1) * effective_page_size
    if offset > settings.portal_max_offset:
        return QueryLimitViolation(
            violation_type="DEEP_PAGINATION_REJECTED",
            message=f"requested pagination exceeds maximum supported offset of {settings.portal_max_offset}.",
            requested_value={"page": page, "page_size": effective_page_size, "offset": offset},
            allowed_value=settings.portal_max_offset,
        )
    return None


def _effective_page_size(request: Request) -> int:
    endpoint = normalized_endpoint_from_request(request)
    raw_page_size = _int_query_param(request, "page_size")
    if raw_page_size is not None:
        return max(1, min(raw_page_size, _max_page_size_for_endpoint(endpoint)))

    raw_limit = _int_query_param(request, "limit")
    if raw_limit is not None:
        return max(1, min(raw_limit, _max_limit_for_endpoint(endpoint)))

    return (
        _route_default_int(request, "page_size", max_value=_max_page_size_for_endpoint(endpoint))
        or _route_default_int(request, "limit", max_value=_max_limit_for_endpoint(endpoint))
        or _max_page_size_for_endpoint(endpoint)
    )


def _date_range_from_request(request: Request) -> tuple[date | None, date | None]:
    params = request.query_params
    raw_from = (
        params.get("published_from")
        or params.get("date_from")
        or params.get("start_date")
        or params.get("from_date")
    )
    raw_to = (
        params.get("published_to")
        or params.get("date_to")
        or params.get("end_date")
        or params.get("to_date")
    )
    return _date_from_iso(raw_from), _date_from_iso(raw_to)


def _date_from_iso(value: str | None) -> date | None:
    if not value:
        return None
    try:
        return date.fromisoformat(value)
    except ValueError:
        return None


def _int_query_param(request: Request, name: str) -> int | None:
    value = request.query_params.get(name)
    if value is None:
        return None
    try:
        return int(value)
    except ValueError:
        return None


def _route_default_int(request: Request, param_name: str, *, max_value: int) -> int | None:
    endpoint = request.scope.get("endpoint")
    if endpoint is None:
        return None
    parameter = inspect.signature(endpoint).parameters.get(param_name)
    if parameter is None:
        return None
    default = parameter.default
    value = getattr(default, "default", default)
    if isinstance(value, int):
        return max(1, min(value, max_value))
    return None


def _max_page_size_for_endpoint(normalized_endpoint: str) -> int:
    if normalized_endpoint.endswith("/comments"):
        return settings.portal_max_comments_per_page
    return settings.portal_max_page_size


def _max_limit_for_endpoint(normalized_endpoint: str) -> int:
    if normalized_endpoint == "/portal/geo/points":
        return settings.portal_max_geographic_points
    return settings.portal_max_limit


def _record_query_limit_violation(
    *,
    request: Request,
    user_id: UUID,
    violation: QueryLimitViolation,
) -> None:
    detected_at = datetime.now(UTC)
    endpoint = normalized_endpoint_from_request(request)
    event = PortalSecurityEvent(
        event_type=f"PORTAL_{violation.violation_type}",
        severity="medium",
        user_id=str(user_id),
        client_ip=_client_ip_from_request(request),
        endpoint=endpoint,
        detected_at=detected_at,
        window_start=detected_at,
        window_end=detected_at,
        request_count=1,
        metadata={
            "violation_type": violation.violation_type,
            "normalized_endpoint": endpoint,
            "path": request.url.path,
            "requested_value": violation.requested_value,
            "allowed_value": violation.allowed_value,
            "detected_at": detected_at.isoformat(),
            "method": request.method,
            "resource_id": _path_resource_id(request),
            "user_agent": _truncate_header(request.headers.get("user-agent"), 256),
            "request_id": _truncate_header(
                request.headers.get("x-request-id") or request.headers.get("x-correlation-id"),
                128,
            ),
        },
    )

    try:
        from app.features.portal.audit.service import record_portal_query_limit_security_event

        record_portal_query_limit_security_event(event)
    except Exception:
        logger.exception(
            "Portal query limit security event logging failed before response",
            extra={
                "event": "portal_query_limit_security_event_pre_response_failed",
                "user_id": str(user_id),
                "endpoint": endpoint,
            },
        )


def _client_ip_from_request(request: Request) -> str | None:
    if request.client is None:
        return None
    return request.client.host


def _truncate_header(value: str | None, max_length: int) -> str | None:
    if not value:
        return None
    return value[:max_length]


def _path_resource_id(request: Request) -> str | None:
    path_params = request.path_params
    for param_name in ("content_id", "issue_id", "topic", "region_code"):
        value = path_params.get(param_name)
        if value is not None:
            return str(value)
    return None
