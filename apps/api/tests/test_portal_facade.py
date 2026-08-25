from __future__ import annotations

import os
import unittest
from datetime import UTC, datetime
from unittest.mock import patch

os.environ.setdefault("AUTH_JWT_SECRET", "test-suite-secret-0123456789abcdef")
os.environ.setdefault("TOTP_ENCRYPTION_KEY", "test-suite-totp-encryption-key-0123456789abcdef")
os.environ.setdefault("API_CORS_ALLOWED_ORIGINS", "http://localhost:5173")

from app.features.portal import service
from app.features.portal.dependencies import require_portal_user
from app.main import app


class PortalRouteContractTests(unittest.TestCase):
    def test_portal_routes_are_registered_and_secured(self) -> None:
        routes = {route.path: route for route in app.routes}
        expected_routes = {
            "/portal/overview",
            "/portal/analytics/sources",
            "/portal/analytics/engagement",
            "/portal/analytics/{dimension}",
            "/portal/issues",
            "/portal/issues/{issue_id}",
            "/portal/issues/{issue_id}/contents",
            "/portal/issues/{issue_id}/growth",
            "/portal/issues/{issue_id}/conversation",
            "/portal/contents",
            "/portal/contents/{content_id}",
            "/portal/contents/{content_id}/comments",
            "/portal/contents/high-engagement",
            "/portal/comment-coverage",
            "/portal/geo/summary",
            "/portal/geo/regions",
            "/portal/geo/regions/{region_code}",
            "/portal/geo/regions/{region_code}/contents",
            "/portal/geo/regions/{region_code}/issues",
            "/portal/geo/points",
            "/portal/geo/growth",
        }

        self.assertTrue(expected_routes.issubset(routes))
        for path in expected_routes:
            dependant = getattr(routes[path], "dependant", None)
            dependency_calls = {dependency.call for dependency in getattr(dependant, "dependencies", [])}
            self.assertIn(require_portal_user, dependency_calls, path)


class PortalServiceContractTests(unittest.TestCase):
    @patch("app.features.portal.service.issue_service.list_issue_summaries")
    def test_issue_list_hides_admin_only_issue_fields(self, list_issue_summaries_mock) -> None:
        now = datetime(2026, 8, 25, 4, 0, tzinfo=UTC)
        list_issue_summaries_mock.return_value = [
            {
                "id": 10,
                "issue_name": "Banjir Jakarta",
                "issue_scope": "REGIONAL",
                "primary_topic": "Bencana",
                "status": "ACTIVE",
                "content_count": 7,
                "first_seen_at": now,
                "last_seen_at": now,
                "prompt_version": "admin-only",
            }
        ]

        response = service.list_issues(platform="instagram")
        payload = response.items[0].model_dump()

        self.assertNotIn("prompt_version", payload)
        self.assertIsNone(payload["warning_signal"])
        self.assertFalse(payload["growth"]["available"])

    @patch("app.features.portal.service.issue_service.get_issue_detail_with_cluster_view")
    def test_issue_detail_hides_similarity_diagnostics(self, issue_detail_mock) -> None:
        now = datetime(2026, 8, 25, 4, 0, tzinfo=UTC)
        issue_detail_mock.return_value = {
            "id": 10,
            "issue_name": "Banjir Jakarta",
            "issue_scope": "REGIONAL",
            "primary_topic": "Bencana",
            "status": "ACTIVE",
            "content_count": 1,
            "first_seen_at": now,
            "last_seen_at": now,
            "prompt_version": "admin-only",
            "contents": [
                {
                    "content_id": 22,
                    "content_url": "https://example.test/content/22",
                    "issue_assignment_status": "ASSIGNED",
                    "similarity": 0.91,
                    "cluster_probability": 0.83,
                }
            ],
            "cluster_diagnostics": {"mean_similarity": 0.91},
        }

        response = service.get_issue(issue_id=10, platform="instagram")
        payload = response.model_dump()

        self.assertNotIn("prompt_version", payload)
        self.assertNotIn("cluster_diagnostics", payload)
        self.assertNotIn("similarity", payload["contents"][0])
        self.assertFalse(payload["conversation"]["available"])


if __name__ == "__main__":
    unittest.main()
