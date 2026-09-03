from __future__ import annotations

import logging
from dataclasses import dataclass
from math import ceil
from typing import Any
from uuid import UUID

from fastapi import HTTPException, Request, status
from redis import Redis, RedisError

from app.config import settings
from app.features.portal.rate_limit.policies import (
    PortalRateLimitPolicy,
    normalized_endpoint_from_request,
    policy_for_endpoint,
)

logger = logging.getLogger(__name__)

_redis_client: Redis | None = None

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
    remaining: int
    retry_after: int
    reset_seconds: int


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
            _log_rate_limit_exceeded(
                user_id=user_id,
                client_ip=client_ip,
                normalized_endpoint=normalized_endpoint,
                policy=policy,
                scope="user_endpoint",
            )
            raise _rate_limit_exception(policy=policy, result=user_result)

        if client_ip:
            ip_result = _hit_fixed_window(
                _ip_global_key(client_ip=client_ip),
                limit=settings.portal_rate_limit_global_ip_per_minute,
                window_seconds=policy.window_seconds,
            )
            if not ip_result.allowed:
                _log_rate_limit_exceeded(
                    user_id=user_id,
                    client_ip=client_ip,
                    normalized_endpoint=normalized_endpoint,
                    policy=PortalRateLimitPolicy(
                        tier="global_ip",
                        limit=settings.portal_rate_limit_global_ip_per_minute,
                        window_seconds=policy.window_seconds,
                    ),
                    scope="global_ip",
                )
                raise _rate_limit_exception(
                    policy=PortalRateLimitPolicy(
                        tier="global_ip",
                        limit=settings.portal_rate_limit_global_ip_per_minute,
                        window_seconds=policy.window_seconds,
                    ),
                    result=ip_result,
                )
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


def _endpoint_key_component(normalized_endpoint: str) -> str:
    return normalized_endpoint.replace("/", "~").replace(" ", "_")


def _user_endpoint_key(*, user_id: UUID, normalized_endpoint: str) -> str:
    endpoint = _endpoint_key_component(normalized_endpoint)
    return f"{settings.redis_key_prefix}portal-rate:user:{user_id}:{endpoint}"


def _ip_global_key(*, client_ip: str) -> str:
    return f"{settings.redis_key_prefix}portal-rate:ip:{client_ip}:global"


def _log_rate_limit_exceeded(
    *,
    user_id: UUID,
    client_ip: str | None,
    normalized_endpoint: str,
    policy: PortalRateLimitPolicy,
    scope: str,
) -> None:
    logger.warning(
        "portal_rate_limit_exceeded",
        extra={
            "event": "portal_rate_limit_exceeded",
            "user_id": str(user_id),
            "client_ip": client_ip,
            "normalized_endpoint": normalized_endpoint,
            "limit": policy.limit,
            "window": policy.window_seconds,
            "tier": policy.tier,
            "scope": scope,
        },
    )


def _set_redis_client_for_tests(client: Any | None) -> None:
    global _redis_client
    _redis_client = client

