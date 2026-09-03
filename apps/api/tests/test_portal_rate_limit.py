from __future__ import annotations

import os
import threading
import time
import unittest
from datetime import UTC, datetime
from math import ceil
from unittest.mock import patch
from uuid import UUID

from redis import RedisError

os.environ.setdefault("AUTH_JWT_SECRET", "test-suite-secret-0123456789abcdef")
os.environ.setdefault("TOTP_ENCRYPTION_KEY", "test-suite-totp-encryption-key-0123456789abcdef")
os.environ.setdefault("API_CORS_ALLOWED_ORIGINS", "http://localhost:5173")

from fastapi import APIRouter, Depends, FastAPI, HTTPException, status
from fastapi.testclient import TestClient

from app.config import settings
from app.features.auth.dependencies import get_current_user
from app.features.auth.schemas import AuthUserResponse
from app.features.portal.audit.middleware import portal_audit_middleware
from app.features.portal.dependencies import require_portal_user
from app.features.portal.rate_limit import limiter
from app.features.portal.rate_limit.policies import policy_for_endpoint
from app.response import http_exception_handler, success_response

USER_A = UUID("11111111-1111-1111-1111-111111111111")
USER_B = UUID("22222222-2222-2222-2222-222222222222")


class FakeRedis:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._data: dict[str, tuple[int, float]] = {}
        self.fail = False

    def eval(self, script: str, numkeys: int, key: str, window_seconds: int):
        _ = (script, numkeys)
        if self.fail:
            raise RedisError("redis unavailable")

        with self._lock:
            now = time.time()
            value, expires_at = self._data.get(key, (0, 0.0))
            if expires_at <= now:
                value = 0
                expires_at = now + int(window_seconds)
            value += 1
            self._data[key] = (value, expires_at)
            return [value, max(1, ceil(expires_at - now))]

    def set(self, key: str, value: str, *, ex: int, nx: bool = False):
        if self.fail:
            raise RedisError("redis unavailable")

        with self._lock:
            now = time.time()
            existing = self._data.get(key)
            if nx and existing is not None and existing[1] > now:
                return None
            self._data[key] = (value, now + int(ex))
            return True

    def expire_all(self) -> None:
        with self._lock:
            self._data = {}


def _user(user_id: UUID, *, is_active: bool = True) -> AuthUserResponse:
    now = datetime(2026, 9, 3, 8, 0, tzinfo=UTC)
    return AuthUserResponse(
        id=user_id,
        email=f"{user_id}@example.test",
        display_name="Portal User",
        role="viewer",
        is_active=is_active,
        last_login_at=now,
        created_at=now,
        updated_at=now,
    )


def _test_app(user_id: UUID = USER_A, *, is_active: bool = True, audit: bool = False) -> FastAPI:
    app = FastAPI()
    app.add_exception_handler(HTTPException, http_exception_handler)
    if audit:
        app.middleware("http")(portal_audit_middleware)

    router = APIRouter(prefix="/portal", dependencies=[Depends(require_portal_user)])

    @router.get("/overview")
    def overview():
        return success_response({"ok": True})

    @router.get("/issues")
    def issues():
        return success_response({"ok": True})

    @router.get("/issues/{issue_id}")
    def issue_detail(issue_id: int):
        return success_response({"issue_id": issue_id})

    @router.get("/contents/{content_id}/comment-analysis")
    def comment_analysis(content_id: int):
        return success_response({"content_id": content_id})

    app.include_router(router)
    app.dependency_overrides[get_current_user] = lambda: _user(user_id, is_active=is_active)
    return app


class PortalRateLimitTests(unittest.TestCase):
    def setUp(self) -> None:
        self.redis = FakeRedis()
        limiter._set_redis_client_for_tests(self.redis)
        self.security_events = []
        self.security_event_patcher = patch(
            "app.features.portal.audit.service.record_portal_rate_limit_security_event",
            side_effect=lambda event: self.security_events.append(event),
        )
        self.record_security_event_mock = self.security_event_patcher.start()
        self.previous_settings = {
            "portal_rate_limit_enabled": settings.portal_rate_limit_enabled,
            "portal_rate_limit_default_per_minute": settings.portal_rate_limit_default_per_minute,
            "portal_rate_limit_comments_per_minute": settings.portal_rate_limit_comments_per_minute,
            "portal_rate_limit_audience_per_minute": settings.portal_rate_limit_audience_per_minute,
            "portal_rate_limit_geographic_summary_per_minute": settings.portal_rate_limit_geographic_summary_per_minute,
            "portal_rate_limit_geo_points_per_minute": settings.portal_rate_limit_geo_points_per_minute,
            "portal_rate_limit_wordcloud_per_minute": settings.portal_rate_limit_wordcloud_per_minute,
            "portal_rate_limit_comment_analysis_per_minute": settings.portal_rate_limit_comment_analysis_per_minute,
            "portal_rate_limit_global_ip_per_minute": settings.portal_rate_limit_global_ip_per_minute,
        }
        settings.portal_rate_limit_enabled = True
        settings.portal_rate_limit_default_per_minute = 2
        settings.portal_rate_limit_comments_per_minute = 2
        settings.portal_rate_limit_audience_per_minute = 2
        settings.portal_rate_limit_geographic_summary_per_minute = 2
        settings.portal_rate_limit_geo_points_per_minute = 2
        settings.portal_rate_limit_wordcloud_per_minute = 2
        settings.portal_rate_limit_comment_analysis_per_minute = 1
        settings.portal_rate_limit_global_ip_per_minute = 100

    def tearDown(self) -> None:
        self.security_event_patcher.stop()
        for name, value in self.previous_settings.items():
            setattr(settings, name, value)
        limiter._set_redis_client_for_tests(None)

    def test_normal_requests_under_limit_are_allowed(self) -> None:
        client = TestClient(_test_app())

        self.assertEqual(client.get("/portal/issues").status_code, 200)
        self.assertEqual(client.get("/portal/issues").status_code, 200)
        self.assertEqual(self.security_events, [])

    def test_limit_exceeded_returns_429_with_standard_error_schema_and_headers(self) -> None:
        client = TestClient(_test_app())

        self.assertEqual(client.get("/portal/issues").status_code, 200)
        self.assertEqual(client.get("/portal/issues").status_code, 200)
        response = client.get("/portal/issues")

        self.assertEqual(response.status_code, 429)
        self.assertEqual(response.json()["success"], False)
        self.assertEqual(response.json()["errors"][0]["code"], "PORTAL_RATE_LIMIT_EXCEEDED")
        self.assertEqual(response.headers["Retry-After"], "60")
        self.assertEqual(response.headers["X-RateLimit-Limit"], "2")
        self.assertEqual(response.headers["X-RateLimit-Remaining"], "0")
        self.assertEqual(len(self.security_events), 1)
        event = self.security_events[0]
        self.assertEqual(event.event_type, "PORTAL_RATE_LIMIT_EXCEEDED")
        self.assertEqual(event.severity, "medium")
        self.assertEqual(event.user_id, str(USER_A))
        self.assertEqual(event.client_ip, "testclient")
        self.assertEqual(event.endpoint, "/portal/issues")
        self.assertEqual(event.request_count, 3)
        self.assertEqual(event.metadata["rate_limit_scope"], "USER_ENDPOINT")
        self.assertEqual(event.metadata["limit"], 2)
        self.assertEqual(event.metadata["current_count"], 3)
        self.assertEqual(event.metadata["window_seconds"], 60)

    def test_different_users_have_isolated_primary_limits(self) -> None:
        client_a = TestClient(_test_app(USER_A))
        client_b = TestClient(_test_app(USER_B))

        client_a.get("/portal/issues")
        client_a.get("/portal/issues")

        self.assertEqual(client_a.get("/portal/issues").status_code, 429)
        self.assertEqual(client_b.get("/portal/issues").status_code, 200)

    def test_user_endpoint_limits_are_isolated(self) -> None:
        client = TestClient(_test_app())

        client.get("/portal/issues")
        client.get("/portal/issues")

        self.assertEqual(client.get("/portal/issues").status_code, 429)
        self.assertEqual(client.get("/portal/overview").status_code, 200)

    def test_resource_ids_share_the_normalized_endpoint_bucket(self) -> None:
        client = TestClient(_test_app())

        self.assertEqual(client.get("/portal/issues/101").status_code, 200)
        self.assertEqual(client.get("/portal/issues/102").status_code, 200)
        self.assertEqual(client.get("/portal/issues/103").status_code, 429)

    def test_comment_analysis_uses_lower_tier_than_normal_endpoints(self) -> None:
        self.assertLess(
            policy_for_endpoint("/portal/contents/{content_id}/comment-analysis").limit,
            policy_for_endpoint("/portal/issues").limit,
        )
        client = TestClient(_test_app())

        self.assertEqual(client.get("/portal/contents/10/comment-analysis").status_code, 200)
        self.assertEqual(client.get("/portal/contents/10/comment-analysis").status_code, 429)

    def test_secondary_ip_guard_limits_multiple_users_from_same_ip(self) -> None:
        settings.portal_rate_limit_default_per_minute = 100
        settings.portal_rate_limit_global_ip_per_minute = 2
        client_a = TestClient(_test_app(USER_A))
        client_b = TestClient(_test_app(USER_B))

        self.assertEqual(client_a.get("/portal/issues").status_code, 200)
        self.assertEqual(client_b.get("/portal/overview").status_code, 200)

        response = client_b.get("/portal/issues")
        self.assertEqual(response.status_code, 429)
        self.assertEqual(response.headers["X-RateLimit-Limit"], "2")
        self.assertEqual(len(self.security_events), 1)
        self.assertEqual(self.security_events[0].metadata["rate_limit_scope"], "GLOBAL_IP")
        self.assertEqual(self.security_events[0].request_count, 3)
        self.assertEqual(client_a.get("/portal/overview").status_code, 429)
        self.assertEqual(len(self.security_events), 1)

    def test_redis_failure_fails_open_and_logs(self) -> None:
        self.redis.fail = True
        client = TestClient(_test_app())

        with self.assertLogs("app.features.portal.rate_limit.limiter", level="ERROR") as logs:
            response = client.get("/portal/issues")

        self.assertEqual(response.status_code, 200)
        self.assertIn("portal_rate_limiter_unavailable", "\n".join(logs.output))

    def test_repeated_429_in_same_window_suppresses_duplicate_security_events(self) -> None:
        client = TestClient(_test_app())

        client.get("/portal/issues")
        client.get("/portal/issues")
        self.assertEqual(client.get("/portal/issues").status_code, 429)
        self.assertEqual(client.get("/portal/issues").status_code, 429)
        self.assertEqual(client.get("/portal/issues").status_code, 429)

        self.assertEqual(len(self.security_events), 1)
        self.assertEqual(self.security_events[0].request_count, 3)

    def test_next_window_can_record_a_new_security_event(self) -> None:
        client = TestClient(_test_app())

        client.get("/portal/issues")
        client.get("/portal/issues")
        self.assertEqual(client.get("/portal/issues").status_code, 429)
        self.redis.expire_all()
        client.get("/portal/issues")
        client.get("/portal/issues")
        self.assertEqual(client.get("/portal/issues").status_code, 429)

        self.assertEqual(len(self.security_events), 2)

    def test_rate_limit_security_event_logging_failure_keeps_429(self) -> None:
        self.record_security_event_mock.side_effect = RuntimeError("audit db unavailable")
        client = TestClient(_test_app())

        client.get("/portal/issues")
        client.get("/portal/issues")
        response = client.get("/portal/issues")

        self.assertEqual(response.status_code, 429)

    def test_rate_limit_security_events_are_not_merged_between_users(self) -> None:
        settings.portal_rate_limit_default_per_minute = 1
        client_a = TestClient(_test_app(USER_A))
        client_b = TestClient(_test_app(USER_B))

        client_a.get("/portal/issues")
        self.assertEqual(client_a.get("/portal/issues").status_code, 429)
        client_b.get("/portal/issues")
        self.assertEqual(client_b.get("/portal/issues").status_code, 429)

        self.assertEqual(len(self.security_events), 2)
        self.assertEqual({event.user_id for event in self.security_events}, {str(USER_A), str(USER_B)})

    def test_rate_limit_security_events_are_not_merged_between_endpoints(self) -> None:
        settings.portal_rate_limit_default_per_minute = 1
        client = TestClient(_test_app())

        client.get("/portal/issues")
        self.assertEqual(client.get("/portal/issues").status_code, 429)
        client.get("/portal/overview")
        self.assertEqual(client.get("/portal/overview").status_code, 429)

        self.assertEqual(len(self.security_events), 2)
        self.assertEqual({event.endpoint for event in self.security_events}, {"/portal/issues", "/portal/overview"})

    def test_security_event_metadata_uses_normalized_endpoint_and_excludes_sensitive_headers(self) -> None:
        client = TestClient(_test_app())

        client.get("/portal/issues/101")
        client.get("/portal/issues/102")
        response = client.get(
            "/portal/issues/103",
            headers={
                "Authorization": "Bearer secret-token",
                "Cookie": "analytics_access_token=secret-cookie",
                "User-Agent": "pytest",
                "X-Request-ID": "req-123",
            },
        )

        self.assertEqual(response.status_code, 429)
        event = self.security_events[0]
        self.assertEqual(event.endpoint, "/portal/issues/{issue_id}")
        self.assertEqual(event.metadata["resource_id"], "103")
        self.assertEqual(event.metadata["method"], "GET")
        self.assertEqual(event.metadata["request_id"], "req-123")
        self.assertEqual(event.metadata["user_agent"], "pytest")
        self.assertNotIn("Authorization", event.metadata)
        self.assertNotIn("Cookie", event.metadata)
        self.assertNotIn("secret-token", str(event.metadata))
        self.assertNotIn("secret-cookie", str(event.metadata))

    def test_generic_portal_audit_still_records_429_response(self) -> None:
        client = TestClient(_test_app(audit=True))
        audit_events = []

        with patch(
            "app.features.portal.audit.middleware.record_portal_audit_event",
            side_effect=lambda event: audit_events.append(event),
        ):
            client.get("/portal/issues")
            client.get("/portal/issues")
            response = client.get("/portal/issues")

        self.assertEqual(response.status_code, 429)
        self.assertEqual(audit_events[-1].response_status, 429)
        self.assertEqual(audit_events[-1].endpoint, "/portal/issues")

    def test_authentication_failure_is_not_converted_to_429(self) -> None:
        app = _test_app()
        app.dependency_overrides[get_current_user] = lambda: (_ for _ in ()).throw(
            HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="no token")
        )
        client = TestClient(app)

        with patch("app.features.portal.dependencies.ensure_portal_rate_limit") as ensure_mock:
            response = client.get("/portal/issues")

        self.assertEqual(response.status_code, 401)
        ensure_mock.assert_not_called()

    def test_inactive_user_forbidden_is_not_converted_to_429(self) -> None:
        client = TestClient(_test_app(is_active=False))

        with patch("app.features.portal.dependencies.ensure_portal_rate_limit") as ensure_mock:
            response = client.get("/portal/issues")

        self.assertEqual(response.status_code, 403)
        ensure_mock.assert_not_called()


class FixedWindowAtomicityTests(unittest.TestCase):
    def setUp(self) -> None:
        self.redis = FakeRedis()
        limiter._set_redis_client_for_tests(self.redis)

    def tearDown(self) -> None:
        limiter._set_redis_client_for_tests(None)

    def test_fixed_window_increment_is_atomic_under_concurrency(self) -> None:
        allowed_count = 0
        allowed_count_lock = threading.Lock()

        def hit_limiter() -> None:
            nonlocal allowed_count
            result = limiter._hit_fixed_window("test:key", limit=10, window_seconds=60)
            if result.allowed:
                with allowed_count_lock:
                    allowed_count += 1

        threads = [threading.Thread(target=hit_limiter) for _ in range(50)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()

        self.assertEqual(allowed_count, 10)


if __name__ == "__main__":
    unittest.main()
