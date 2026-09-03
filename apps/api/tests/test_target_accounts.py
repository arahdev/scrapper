import json
import os
import unittest
from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

os.environ.setdefault("AUTH_JWT_SECRET", "test-suite-secret-0123456789abcdef")
os.environ.setdefault("TOTP_ENCRYPTION_KEY", "test-suite-totp-encryption-key-0123456789abcdef")
os.environ.setdefault("API_CORS_ALLOWED_ORIGINS", "http://localhost:5173")

from fastapi.responses import Response

from app.features.targets.router import proxy_target_profile_image, public_router
from app.repositories.target_account_repository import create_social_target_account


class TargetAccountProfileImageProxyTests(unittest.TestCase):
    def test_profile_image_route_uses_target_account_id_lookup(self) -> None:
        with (
            patch(
                "app.features.targets.router.get_target_account_profile_picture_url",
                return_value="social_target_accounts/instagram/42/profile_picture.jpg",
            ) as get_profile_picture_url,
            patch(
                "app.features.targets.router.fetch_content_media",
                return_value=Response(content=b"image", media_type="image/jpeg"),
            ) as fetch_media,
        ):
            response = proxy_target_profile_image(42, platform="instagram")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.body, b"image")
        get_profile_picture_url.assert_called_once_with(42, platform="instagram")
        fetch_media.assert_called_once_with("social_target_accounts/instagram/42/profile_picture.jpg")

    def test_legacy_profile_image_query_url_route_is_removed(self) -> None:
        get_paths = {
            getattr(route, "path", "")
            for route in public_router.routes
            if "GET" in getattr(route, "methods", set())
        }

        self.assertNotIn("/public/social-target-accounts/profile-image", get_paths)
        self.assertIn("/public/social-target-accounts/{target_account_id}/profile-image", get_paths)


class TargetAccountRepositoryTests(unittest.TestCase):
    @patch("app.repositories.target_account_repository.require_social_platform")
    @patch("app.repositories.target_account_repository._has_target_account_column", return_value=True)
    @patch("app.repositories.target_account_repository.db_connection")
    def test_create_target_account_persists_geo_context_jsonb(
        self,
        db_connection,
        _has_column,
        _require_platform,
    ) -> None:
        now = datetime.now(UTC)
        connection = MagicMock()
        cursor = MagicMock()
        _require_platform.return_value = SimpleNamespace(base_url="https://www.instagram.com")
        db_connection.return_value.__enter__.return_value = connection
        connection.cursor.return_value.__enter__.return_value = cursor
        cursor.fetchone.return_value = (
            101,
            "instagram",
            "Makassar News",
            "makassarnews",
            "MEDIA",
            "https://www.instagram.com/makassarnews/",
            True,
            True,
            "MIN_COMMENT_COUNT",
            500,
            None,
            None,
            None,
            None,
            None,
            None,
            {"city": "Makassar", "province": "Sulawesi Selatan", "country": "Indonesia"},
            now,
            now,
        )

        target = create_social_target_account(
            "Makassar News",
            "makassarnews",
            "MEDIA",
            geo_context={
                "city": " Makassar ",
                "province": "Sulawesi Selatan",
                "country": "Indonesia",
            },
        )

        sql, params = cursor.execute.call_args.args
        geo_context_params = [
            param for param in params if isinstance(param, str) and param.startswith("{")
        ]
        self.assertIn("geo_context", sql)
        self.assertEqual(
            json.loads(geo_context_params[0]),
            {"city": "Makassar", "province": "Sulawesi Selatan", "country": "Indonesia"},
        )
        self.assertEqual(target.geo_context["city"], "Makassar")
        self.assertEqual(target.geo_context["province"], "Sulawesi Selatan")
        connection.commit.assert_called_once()


if __name__ == "__main__":
    unittest.main()
