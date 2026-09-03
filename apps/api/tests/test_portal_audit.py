from __future__ import annotations

import os
import unittest
from datetime import UTC, datetime
from unittest.mock import patch
from uuid import UUID

os.environ.setdefault("AUTH_JWT_SECRET", "test-suite-secret-0123456789abcdef")
os.environ.setdefault("TOTP_ENCRYPTION_KEY", "test-suite-totp-encryption-key-0123456789abcdef")
os.environ.setdefault("API_CORS_ALLOWED_ORIGINS", "http://localhost:5173")

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.testclient import TestClient

from app.features.portal.audit import detector
from app.features.portal.audit import repository
from app.features.portal.audit.middleware import portal_audit_middleware
from app.features.portal.audit.models import PortalAuditEvent, PortalAuditSettings
from app.response import success_response

USER_ID = UUID("11111111-1111-1111-1111-111111111111")


def _test_app() -> FastAPI:
    app = FastAPI()
    app.middleware("http")(portal_audit_middleware)

    @app.get("/portal/items/{content_id}")
    def get_item(
        request: Request,
        content_id: int,
        page: int = Query(default=1),
        page_size: int = Query(default=20),
        date_from: str | None = None,
        date_to: str | None = None,
        search: str | None = None,
    ):
        _ = (content_id, page, page_size, date_from, date_to, search)
        request.state.portal_user_id = USER_ID
        return success_response({"items": [{"id": 1}, {"id": 2}]})

    @app.get("/portal/missing/{issue_id}")
    def missing_item(request: Request, issue_id: int):
        _ = issue_id
        request.state.portal_user_id = USER_ID
        raise HTTPException(status_code=404, detail="not found")

    return app


def _event(endpoint: str = "/portal/items/{content_id}", **overrides) -> PortalAuditEvent:
    values = {
        "timestamp": datetime(2026, 9, 2, 8, 0, tzinfo=UTC),
        "user_id": str(USER_ID),
        "client_ip": "testclient",
        "method": "GET",
        "endpoint": endpoint,
        "path": "/portal/items/42",
        "response_status": 200,
        "duration_ms": 5,
    }
    values.update(overrides)
    return PortalAuditEvent(**values)


def _settings() -> PortalAuditSettings:
    return PortalAuditSettings(
        pagination_threshold=3,
        window_minutes=10,
        resource_enumeration_threshold=3,
        expensive_request_threshold=3,
        expensive_distinct_resource_threshold=3,
        history_threshold_ratio=0.9,
        history_request_threshold=3,
        max_history_range_days=90,
    )


class PortalAuditMiddlewareTests(unittest.TestCase):
    def test_authenticated_portal_request_records_sanitized_audit_event(self) -> None:
        client = TestClient(_test_app())
        recorded_events: list[PortalAuditEvent] = []

        def record_event(event: PortalAuditEvent) -> None:
            recorded_events.append(event)

        with patch("app.features.portal.audit.middleware.record_portal_audit_event", side_effect=record_event):
            response = client.get(
                "/portal/items/42",
                params={
                    "page": "2",
                    "page_size": "20",
                    "date_from": "2026-06-01",
                    "date_to": "2026-08-29",
                    "access_token": "secret-token",
                    "password": "secret-password",
                    "search": "x" * 200,
                },
                headers={
                    "Authorization": "Bearer secret",
                    "Cookie": "analytics_access_token=secret",
                    "User-Agent": "pytest",
                    "X-Request-ID": "req-123",
                },
            )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(recorded_events), 1)
        event = recorded_events[0]
        self.assertEqual(event.user_id, str(USER_ID))
        self.assertEqual(event.endpoint, "/portal/items/{content_id}")
        self.assertEqual(event.path, "/portal/items/42")
        self.assertEqual(event.response_status, 200)
        self.assertGreaterEqual(event.duration_ms, 0)
        self.assertEqual(event.resource_type, "content")
        self.assertEqual(event.resource_id, "42")
        self.assertEqual(event.page, 2)
        self.assertEqual(event.page_size, 20)
        self.assertEqual(event.date_from, "2026-06-01")
        self.assertEqual(event.date_to, "2026-08-29")
        self.assertEqual(event.requested_range_days, 90)
        self.assertEqual(event.result_count, 2)
        self.assertEqual(event.user_agent, "pytest")
        self.assertEqual(event.request_id, "req-123")
        self.assertNotIn("access_token", event.query_params)
        self.assertNotIn("password", event.query_params)
        self.assertNotIn("Authorization", event.query_params)
        self.assertNotIn("Cookie", event.query_params)
        self.assertEqual(len(event.query_params["search"]), 120)

    def test_failed_portal_request_is_still_audited(self) -> None:
        client = TestClient(_test_app())
        recorded_events: list[PortalAuditEvent] = []

        with patch(
            "app.features.portal.audit.middleware.record_portal_audit_event",
            side_effect=lambda event: recorded_events.append(event),
        ):
            response = client.get("/portal/missing/99")

        self.assertEqual(response.status_code, 404)
        self.assertEqual(recorded_events[0].endpoint, "/portal/missing/{issue_id}")
        self.assertEqual(recorded_events[0].resource_type, "issue")
        self.assertEqual(recorded_events[0].resource_id, "99")
        self.assertEqual(recorded_events[0].response_status, 404)

    def test_audit_logging_failure_does_not_fail_portal_response(self) -> None:
        client = TestClient(_test_app())
        with patch(
            "app.features.portal.audit.service.repository.insert_audit_event",
            side_effect=RuntimeError("database unavailable"),
        ):
            response = client.get("/portal/items/42")

        self.assertEqual(response.status_code, 200)


class PortalAuditDetectorTests(unittest.TestCase):
    @patch("app.features.portal.audit.detector.repository.list_recent_pages")
    def test_sequential_pagination_pattern_is_detected(self, list_recent_pages) -> None:
        list_recent_pages.return_value = [1, 2, 3]

        events = detector.detect_security_events(_event(page=3), _settings())

        self.assertEqual(events[0].event_type, "PORTAL_PAGINATION_SCRAPING")
        self.assertEqual(events[0].request_count, 3)

    @patch("app.features.portal.audit.detector.repository.summarize_recent_resources")
    def test_many_distinct_resource_ids_are_detected(self, summarize_recent_resources) -> None:
        summarize_recent_resources.return_value = {
            "request_count": 3,
            "distinct_resource_count": 3,
            "numeric_ids": [101, 102, 103],
        }

        events = detector.detect_security_events(_event(resource_id="103"), _settings())

        self.assertEqual(events[0].event_type, "PORTAL_RESOURCE_ENUMERATION")
        self.assertEqual(events[0].metadata["longest_numeric_sequence"], 3)

    @patch("app.features.portal.audit.detector.repository.summarize_recent_resources")
    @patch("app.features.portal.audit.detector.repository.count_recent_expensive_requests")
    def test_repeated_comment_analysis_requests_are_detected(
        self,
        count_recent_expensive_requests,
        summarize_recent_resources,
    ) -> None:
        summarize_recent_resources.return_value = {
            "request_count": 1,
            "distinct_resource_count": 1,
            "numeric_ids": [42],
        }
        count_recent_expensive_requests.side_effect = [
            {"request_count": 3, "distinct_resource_count": 1},
            {"request_count": 3, "distinct_resource_count": 1},
        ]

        events = detector.detect_security_events(
            _event(endpoint="/portal/contents/{content_id}/comment-analysis", resource_id="42"),
            _settings(),
        )

        self.assertEqual(events[0].event_type, "PORTAL_EXPENSIVE_ENDPOINT_ABUSE")

    @patch("app.features.portal.audit.detector.repository.count_recent_large_history_requests")
    def test_repeated_maximum_historical_queries_are_detected(self, count_recent_large_history_requests) -> None:
        count_recent_large_history_requests.return_value = 3

        events = detector.detect_security_events(_event(requested_range_days=90), _settings())

        self.assertEqual(events[0].event_type, "PORTAL_MAX_HISTORY_ABUSE")
        self.assertEqual(events[0].request_count, 3)

    @patch("app.features.portal.audit.detector.repository.count_recent_large_history_requests")
    @patch("app.features.portal.audit.detector.repository.count_recent_expensive_requests")
    @patch("app.features.portal.audit.detector.repository.summarize_recent_resources")
    @patch("app.features.portal.audit.detector.repository.list_recent_pages")
    def test_ordinary_request_does_not_create_false_positive(
        self,
        list_recent_pages,
        summarize_recent_resources,
        count_recent_expensive_requests,
        count_recent_large_history_requests,
    ) -> None:
        list_recent_pages.return_value = [1]
        summarize_recent_resources.return_value = {
            "request_count": 1,
            "distinct_resource_count": 1,
            "numeric_ids": [42],
        }
        count_recent_expensive_requests.return_value = {"request_count": 1, "distinct_resource_count": 1}
        count_recent_large_history_requests.return_value = 1

        events = detector.detect_security_events(
            _event(page=1, resource_id="42", requested_range_days=7),
            _settings(),
        )

        self.assertEqual(events, [])


class _FakeCursor:
    def __init__(self) -> None:
        self.sql = ""
        self.params = ()

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        return None

    def execute(self, sql, params) -> None:
        self.sql = sql
        self.params = params

    def fetchone(self):
        return (0, 0)


class _FakeConnection:
    def __init__(self, cursor: _FakeCursor) -> None:
        self._cursor = cursor

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        return None

    def cursor(self):
        return self._cursor


class PortalAuditRepositoryTests(unittest.TestCase):
    def test_expensive_request_counter_casts_nullable_resource_filter(self) -> None:
        cursor = _FakeCursor()

        with patch("app.features.portal.audit.repository.db_connection", return_value=_FakeConnection(cursor)):
            result = repository.count_recent_expensive_requests(
                user_id=str(USER_ID),
                endpoint="/portal/contents/{content_id}/comment-analysis",
                resource_id=None,
                since=datetime(2026, 9, 2, 8, 0, tzinfo=UTC),
            )

        self.assertEqual(result, {"request_count": 0, "distinct_resource_count": 0})
        self.assertIn("%s::text is null", cursor.sql)
        self.assertIn("resource_id = %s::text", cursor.sql)
        self.assertIsNone(cursor.params[3])
        self.assertIsNone(cursor.params[4])


if __name__ == "__main__":
    unittest.main()
