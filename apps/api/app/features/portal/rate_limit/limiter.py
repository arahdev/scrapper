from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from math import ceil
from typing import Any, Literal
from uuid import UUID

from fastapi import HTTPException, Request, status
from redis import Redis, RedisError

from app.config import settings
from app.features.portal.audit.models import PortalSecurityEvent
from app.features.portal.rate_limit.policies import (
    PortalRateLimitPolicy,
    normalized_endpoint_from_request,
    policy_for_endpoint,
)

logger = logging.getLogger(__name__)

_redis_client: Redis | None = None
RateLimitScope = Literal["USER_ENDPOINT", "GLOBAL_IP"]

_FIXED_WINDOW_SCRIPT = """
local current = redis.call("INCR", KEYS[1])
if current == 1 then
  redis.call("EXPIRE", KEYS[1], ARGV[1])
end
local ttl = redis.call("TTL", KEYS[1])
return {current, ttl}
"""


@dataclass(frozen=True)
class _RateLimitResult:
    allowed: bool
    current_count: int
    remaining: int
    retry_after: int
    reset_seconds: int


@dataclass(frozen=True)
class _RateLimitDecision:
    scope: RateLimitScope
    user_id: UUID
    client_ip: str | None
    normalized_endpoint: str
    policy: PortalRateLimitPolicy
    result: _RateLimitResult
    method: str
    resource_id: str | None
    user_agent: str | None
    request_id: str | None


def ensure_portal_rate_limit(request: Request, user_id: UUID) -> None:
    if not settings.portal_rate_limit_enabled:
        return

    normalized_endpoint = normalized_endpoint_from_request(request)
    policy = policy_for_endpoint(normalized_endpoint)
    client_ip = _client_ip_from_request(request)

    try:
        user_result = _hit_fixed_window(
            _user_endpoint_key(user_id=user_id, normalized_endpoint=normalized_endpoint),
            limit=policy.limit,
            window_seconds=policy.window_seconds,
        )
        if not user_result.allowed:
            decision = _rate_limit_decision(
                request=request,
                user_id=user_id,
                client_ip=client_ip,
                normalized_endpoint=normalized_endpoint,
                policy=policy,
                result=user_result,
                scope="USER_ENDPOINT",
            )
            _handle_rate_limit_exceeded(decision)
            raise _rate_limit_exception(policy=decision.policy, result=decision.result)

        if client_ip:
            ip_policy = PortalRateLimitPolicy(
                tier="global_ip",
                limit=settings.portal_rate_limit_global_ip_per_minute,
                window_seconds=policy.window_seconds,
            )
            ip_result = _hit_fixed_window(
                _ip_global_key(client_ip=client_ip),
                limit=ip_policy.limit,
                window_seconds=ip_policy.window_seconds,
            )
            if not ip_result.allowed:
                decision = _rate_limit_decision(
                    request=request,
                    user_id=user_id,
                    client_ip=client_ip,
                    normalized_endpoint=normalized_endpoint,
                    policy=ip_policy,
                    result=ip_result,
                    scope="GLOBAL_IP",
                )
                _handle_rate_limit_exceeded(decision)
                raise _rate_limit_exception(policy=decision.policy, result=decision.result)
    except HTTPException:
        raise
    except RedisError:
        logger.exception(
            "portal_rate_limiter_unavailable",
            extra={
                "event": "portal_rate_limiter_unavailable",
                "user_id": str(user_id),
                "client_ip": client_ip,
                "normalized_endpoint": normalized_endpoint,
            },
        )


def _redis() -> Redis:
    global _redis_client
    if _redis_client is None:
        _redis_client = Redis.from_url(settings.redis_url, decode_responses=True)
    return _redis_client


def _hit_fixed_window(key: str, *, limit: int, window_seconds: int) -> _RateLimitResult:
    current, ttl = _redis().eval(_FIXED_WINDOW_SCRIPT, 1, key, window_seconds)
    request_count = int(current)
    reset_seconds = max(1, int(ttl))
    remaining = max(0, limit - request_count)
    return _RateLimitResult(
        allowed=request_count <= limit,
        current_count=request_count,
        remaining=remaining,
        retry_after=reset_seconds,
        reset_seconds=reset_seconds,
    )


def _rate_limit_exception(*, policy: PortalRateLimitPolicy, result: _RateLimitResult) -> HTTPException:
    reset_epoch = ceil(_current_epoch_seconds() + result.reset_seconds)
    return HTTPException(
        status_code=status.HTTP_429_TOO_MANY_REQUESTS,
        detail={
            "message": "Terlalu banyak request. Coba lagi nanti.",
            "errors": [
                {
                    "field": None,
                    "message": "Portal API rate limit terlampaui.",
                    "code": "PORTAL_RATE_LIMIT_EXCEEDED",
                }
            ],
        },
        headers={
            "Retry-After": str(result.retry_after),
            "X-RateLimit-Limit": str(policy.limit),
            "X-RateLimit-Remaining": str(result.remaining),
            "X-RateLimit-Reset": str(reset_epoch),
        },
    )


def _current_epoch_seconds() -> float:
    import time

    return time.time()


def _client_ip_from_request(request: Request) -> str | None:
    if request.client is None:
        return None
    return request.client.host


def _rate_limit_decision(
    *,
    request: Request,
    user_id: UUID,
    client_ip: str | None,
    normalized_endpoint: str,
    policy: PortalRateLimitPolicy,
    result: _RateLimitResult,
    scope: RateLimitScope,
) -> _RateLimitDecision:
    return _RateLimitDecision(
        scope=scope,
        user_id=user_id,
        client_ip=client_ip,
        normalized_endpoint=normalized_endpoint,
        policy=policy,
        result=result,
        method=request.method,
        resource_id=_resource_id_from_request(request),
        user_agent=_truncate_header(request.headers.get("user-agent"), 512),
        request_id=_truncate_header(
            request.headers.get("x-request-id") or request.headers.get("x-correlation-id"),
            128,
        ),
    )


def _resource_id_from_request(request: Request) -> str | None:
    for key in ("issue_id", "content_id", "region_code", "topic"):
        value = request.path_params.get(key)
        if value is not None:
            return str(value)
    return None


def _truncate_header(value: str | None, max_length: int) -> str | None:
    if not value:
        return None
    return value[:max_length]


def _handle_rate_limit_exceeded(decision: _RateLimitDecision) -> None:
    _log_rate_limit_exceeded(decision)
    try:
        _record_rate_limit_security_event(decision)
    except Exception:
        logger.exception(
            "portal_rate_limit_security_event_logging_failed",
            extra={
                "event": "portal_rate_limit_security_event_logging_failed",
                "scope": decision.scope,
                "user_id": str(decision.user_id),
                "client_ip": decision.client_ip,
                "endpoint": decision.normalized_endpoint,
            },
        )


def _record_rate_limit_security_event(decision: _RateLimitDecision) -> None:
    if not _claim_security_event_window(decision):
        return

    detected_at = datetime.now(UTC)
    elapsed_seconds = decision.policy.window_seconds - decision.result.reset_seconds
    window_start = detected_at - timedelta(seconds=max(0, elapsed_seconds))
    window_end = detected_at + timedelta(seconds=decision.result.reset_seconds)
    event = PortalSecurityEvent(
        event_type="PORTAL_RATE_LIMIT_EXCEEDED",
        severity="medium",
        user_id=str(decision.user_id),
        client_ip=decision.client_ip,
        endpoint=decision.normalized_endpoint,
        detected_at=detected_at,
        window_start=window_start,
        window_end=window_end,
        request_count=decision.result.current_count,
        metadata={
            "rate_limit_scope": decision.scope,
            "limit": decision.policy.limit,
            "window_seconds": decision.policy.window_seconds,
            "current_count": decision.result.current_count,
            "detected_at": detected_at.isoformat(),
            "request_id": decision.request_id,
            "method": decision.method,
            "resource_id": decision.resource_id,
            "user_agent": decision.user_agent,
        },
    )

    from app.features.portal.audit.service import record_portal_rate_limit_security_event

    record_portal_rate_limit_security_event(event)


def _claim_security_event_window(decision: _RateLimitDecision) -> bool:
    key = _security_event_dedupe_key(decision)
    return bool(_redis().set(key, "1", ex=decision.result.reset_seconds, nx=True))


def _security_event_dedupe_key(decision: _RateLimitDecision) -> str:
    if decision.scope == "GLOBAL_IP":
        actor = f"ip:{decision.client_ip or 'unknown'}"
        endpoint = "global"
    else:
        actor = f"user:{decision.user_id}"
        endpoint = _endpoint_key_component(decision.normalized_endpoint)
    return f"{settings.redis_key_prefix}portal-security-event:rate-limit:{decision.scope}:{actor}:{endpoint}"


def _endpoint_key_component(normalized_endpoint: str) -> str:
    return normalized_endpoint.replace("/", "~").replace(" ", "_")


def _user_endpoint_key(*, user_id: UUID, normalized_endpoint: str) -> str:
    endpoint = _endpoint_key_component(normalized_endpoint)
    return f"{settings.redis_key_prefix}portal-rate:user:{user_id}:{endpoint}"


def _ip_global_key(*, client_ip: str) -> str:
    return f"{settings.redis_key_prefix}portal-rate:ip:{client_ip}:global"


def _log_rate_limit_exceeded(decision: _RateLimitDecision) -> None:
    logger.warning(
        "portal_rate_limit_exceeded",
        extra={
            "event": "portal_rate_limit_exceeded",
            "scope": decision.scope,
            "user_id": str(decision.user_id),
            "client_ip": decision.client_ip,
            "endpoint": decision.normalized_endpoint,
            "normalized_endpoint": decision.normalized_endpoint,
            "limit": decision.policy.limit,
            "current_count": decision.result.current_count,
            "window_seconds": decision.policy.window_seconds,
            "window": decision.policy.window_seconds,
            "tier": decision.policy.tier,
        },
    )


def _set_redis_client_for_tests(client: Any | None) -> None:
    global _redis_client
    _redis_client = client
