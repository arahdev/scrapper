from __future__ import annotations

import os
import unittest
from datetime import UTC, datetime
from unittest.mock import patch
from uuid import UUID

os.environ.setdefault("AUTH_JWT_SECRET", "test-suite-secret-0123456789abcdef")
os.environ.setdefault("TOTP_ENCRYPTION_KEY", "test-suite-totp-encryption-key-0123456789abcdef")
os.environ.setdefault("API_CORS_ALLOWED_ORIGINS", "http://localhost:5173")

from fastapi import APIRouter, Depends, FastAPI, HTTPException, Query
from fastapi.testclient import TestClient

from app.config import settings
from app.features.auth.dependencies import get_current_user
from app.features.auth.schemas import AuthUserResponse
from app.features.portal.audit.middleware import portal_audit_middleware
from app.features.portal.dependencies import require_portal_user
from app.response import http_exception_handler, success_response

USER_ID = UUID("11111111-1111-1111-1111-111111111111")


def _user() -> AuthUserResponse:
    now = datetime(2026, 9, 3, 8, 0, tzinfo=UTC)
    return AuthUserResponse(
        id=USER_ID,
        email="portal-user@example.test",
        display_name="Portal User",
        role="viewer",
        is_active=True,
        last_login_at=now,
        created_at=now,
        updated_at=now,
    )


def _test_app(*, audit: bool = False) -> FastAPI:
    app = FastAPI()
    app.add_exception_handler(HTTPException, http_exception_handler)
    if audit:
        app.middleware("http")(portal_audit_middleware)

    router = APIRouter(prefix="/portal", dependencies=[Depends(require_portal_user)])

    @router.get("/items")
    def list_items(
        page: int = Query(default=1, ge=1),
        page_size: int = Query(default=20, ge=1),
        date_from: str | None = None,
        date_to: str | None = None,
    ):
        _ = (page, page_size, date_from, date_to)
        return success_response({"ok": True})

    @router.get("/geo/points")
    def list_geo_points(limit: int = Query(default=500, ge=1)):
        return success_response({"limit": limit})

    @router.get("/contents/{content_id}/comments")
    def list_comments(
        content_id: int,
        page: int = Query(default=1, ge=1),
        page_size: int = Query(default=20, ge=1),
    ):
        _ = (content_id, page, page_size)
        return success_response({"ok": True})

    app.include_router(router)
    app.dependency_overrides[get_current_user] = _user
    return app


class PortalQueryLimitTests(unittest.TestCase):
    def setUp(self) -> None:
        self.previous_settings = {
            "portal_rate_limit_enabled": settings.portal_rate_limit_enabled,
            "portal_max_page_size": settings.portal_max_page_size,
            "portal_max_limit": settings.portal_max_limit,
            "portal_default_date_range_days": settings.portal_default_date_range_days,
            "portal_max_date_range_days": settings.portal_max_date_range_days,
            "portal_max_geographic_points": settings.portal_max_geographic_points,
            "portal_max_comments_per_page": settings.portal_max_comments_per_page,
            "portal_max_offset": settings.portal_max_offset,
        }
        settings.portal_rate_limit_enabled = False
        settings.portal_max_page_size = 100
        settings.portal_max_limit = 100
        settings.portal_default_date_range_days = 7
        settings.portal_max_date_range_days = 90
        settings.portal_max_geographic_points = 2000
        settings.portal_max_comments_per_page = 100
        settings.portal_max_offset = 10000
        self.security_events = []
        self.security_patcher = patch(
            "app.features.portal.audit.service.record_portal_query_limit_security_event",
            side_effect=lambda event: self.security_events.append(event),
        )
        self.security_patcher.start()

    def tearDown(self) -> None:
        self.security_patcher.stop()
        for name, value in self.previous_settings.items():
            setattr(settings, name, value)

    def test_page_size_boundaries_are_enforced(self) -> None:
        client = TestClient(_test_app())

        self.assertEqual(client.get("/portal/items?page_size=1").status_code, 200)
        self.assertEqual(client.get("/portal/items?page_size=100").status_code, 200)

        response = client.get("/portal/items?page_size=101")
        self.assertEqual(response.status_code, 422)
        self.assertEqual(response.json()["errors"][0]["code"], "QUERY_LIMIT_EXCEEDED")

        response = client.get("/portal/items?page_size=1000000")
        self.assertEqual(response.status_code, 422)
        self.assertEqual(response.json()["errors"][0]["code"], "QUERY_LIMIT_EXCEEDED")

    def test_date_range_boundaries_are_enforced(self) -> None:
        client = TestClient(_test_app())

        self.assertEqual(client.get("/portal/items?date_from=2026-09-01&date_to=2026-09-07").status_code, 200)
        self.assertEqual(client.get("/portal/items?date_from=2026-06-06&date_to=2026-09-03").status_code, 200)

        response = client.get("/portal/items?date_from=2026-06-05&date_to=2026-09-03")
        self.assertEqual(response.status_code, 422)
        self.assertEqual(response.json()["errors"][0]["code"], "DATE_RANGE_EXCEEDED")

        response = client.get("/portal/items?date_from=2020-01-01&date_to=2026-09-03")
        self.assertEqual(response.status_code, 422)
        self.assertEqual(response.json()["errors"][0]["code"], "DATE_RANGE_EXCEEDED")

    def test_geographic_point_limit_is_endpoint_specific(self) -> None:
        client = TestClient(_test_app())

        self.assertEqual(client.get("/portal/geo/points?limit=2000").status_code, 200)
        response = client.get("/portal/geo/points?limit=2001")

        self.assertEqual(response.status_code, 422)
        self.assertEqual(response.json()["errors"][0]["code"], "QUERY_LIMIT_EXCEEDED")
        self.assertEqual(self.security_events[-1].metadata["allowed_value"], 2000)

    def test_comments_page_size_limit_is_enforced(self) -> None:
        client = TestClient(_test_app())

        self.assertEqual(client.get("/portal/contents/42/comments?page_size=100").status_code, 200)
        response = client.get("/portal/contents/42/comments?page_size=101")

        self.assertEqual(response.status_code, 422)
        self.assertEqual(response.json()["errors"][0]["code"], "QUERY_LIMIT_EXCEEDED")

    def test_deep_pagination_limit_is_enforced(self) -> None:
        client = TestClient(_test_app())

        self.assertEqual(client.get("/portal/items?page=2&page_size=100").status_code, 200)
        self.assertEqual(client.get("/portal/items?page=101&page_size=100").status_code, 200)
        response = client.get("/portal/items?page=102&page_size=100")

        self.assertEqual(response.status_code, 422)
        self.assertEqual(response.json()["errors"][0]["code"], "DEEP_PAGINATION_REJECTED")

    def test_hard_limit_violation_records_safe_security_event(self) -> None:
        client = TestClient(_test_app())

        response = client.get(
            "/portal/items?page_size=1000000&access_token=secret",
            headers={"User-Agent": "pytest", "X-Request-ID": "req-hard-limit"},
        )

        self.assertEqual(response.status_code, 422)
        event = self.security_events[-1]
        self.assertEqual(event.event_type, "PORTAL_QUERY_LIMIT_EXCEEDED")
        self.assertEqual(event.user_id, str(USER_ID))
        self.assertEqual(event.client_ip, "testclient")
        self.assertEqual(event.endpoint, "/portal/items")
        self.assertEqual(event.metadata["normalized_endpoint"], "/portal/items")
        self.assertEqual(event.metadata["violation_type"], "QUERY_LIMIT_EXCEEDED")
        self.assertEqual(event.metadata["requested_value"], 1000000)
        self.assertEqual(event.metadata["allowed_value"], 100)
        self.assertEqual(event.metadata["user_agent"], "pytest")
        self.assertEqual(event.metadata["request_id"], "req-hard-limit")
        self.assertNotIn("access_token", event.metadata)

    def test_security_event_logging_failure_does_not_change_rejection(self) -> None:
        self.security_patcher.stop()
        self.security_patcher = patch(
            "app.features.portal.audit.service.record_portal_query_limit_security_event",
            side_effect=RuntimeError("audit unavailable"),
        )
        self.security_patcher.start()
        client = TestClient(_test_app())

        response = client.get("/portal/items?page_size=1000000")

        self.assertEqual(response.status_code, 422)
        self.assertEqual(response.json()["errors"][0]["code"], "QUERY_LIMIT_EXCEEDED")

    def test_generic_portal_audit_records_hard_limit_rejection(self) -> None:
        client = TestClient(_test_app(audit=True))
        recorded_events = []

        with patch(
            "app.features.portal.audit.middleware.record_portal_audit_event",
            side_effect=lambda event: recorded_events.append(event),
        ):
            response = client.get("/portal/items?page_size=1000000")

        self.assertEqual(response.status_code, 422)
        self.assertEqual(recorded_events[0].response_status, 422)
        self.assertEqual(recorded_events[0].endpoint, "/portal/items")
        self.assertEqual(recorded_events[0].page_size, 1000000)


if __name__ == "__main__":
    unittest.main()
