from __future__ import annotations

import os
import unittest

os.environ.setdefault("AUTH_JWT_SECRET", "test-suite-secret-0123456789abcdef")
os.environ.setdefault("TOTP_ENCRYPTION_KEY", "test-suite-totp-encryption-key-0123456789abcdef")
os.environ.setdefault("API_CORS_ALLOWED_ORIGINS", "http://localhost:5173")

from app.features.auth.dependencies import get_current_user, require_admin_user
from app.main import app


ADMIN_ROUTE_PREFIXES = (
    "/admin/settings",
    "/analytics",
    "/comment-enrichment",
    "/content-enrichment",
    "/content-management",
    "/geo-intelligence",
    "/issue-detection",
    "/jobs",
    "/lab",
    "/pipelines",
    "/social-accounts",
    "/social-extraction-configs",
    "/social-platforms",
    "/social-target-accounts",
    "/users",
)


class AdminAuthorizationContractTests(unittest.TestCase):
    def test_operational_routes_require_admin_user(self) -> None:
        checked_paths: list[str] = []
        checked_prefixes: set[str] = set()

        for route in app.routes:
            path = getattr(route, "path", "")
            if not path.startswith(ADMIN_ROUTE_PREFIXES):
                continue

            checked_paths.append(path)
            checked_prefixes.update(
                prefix for prefix in ADMIN_ROUTE_PREFIXES if path.startswith(prefix)
            )
            dependant = getattr(route, "dependant", None)
            dependency_calls = {dependency.call for dependency in getattr(dependant, "dependencies", [])}

            self.assertIn(require_admin_user, dependency_calls, path)
            self.assertNotIn(get_current_user, dependency_calls, path)

        self.assertTrue(checked_paths)
        self.assertEqual(set(ADMIN_ROUTE_PREFIXES), checked_prefixes)


if __name__ == "__main__":
    unittest.main()
