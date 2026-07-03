from datetime import UTC, datetime, timedelta
import unittest
from uuid import uuid4

from app.main import app
from app.schemas.pipelines import (
    PipelineActionRequest,
    PipelineLimits,
    PipelineStageConfigSelection,
)
from app.services.content.schedule import (
    initial_maturity_due_at,
    maturity_deadline,
    schedule_next_comment_crawl,
    schedule_next_detail_crawl,
)
from app.services.pipeline.validation import validate_pipeline_payload


class ApiRouteContractTests(unittest.TestCase):
    def test_core_routes_are_registered(self) -> None:
        routes = {route.path for route in app.routes}

        expected_routes = {
            "/auth/bootstrap",
            "/auth/login",
            "/auth/logout",
            "/auth/me",
            "/health",
            "/social-platforms",
            "/social-accounts",
            "/social-target-accounts",
            "/social-extraction-configs",
            "/jobs",
            "/lab/instagram/status",
            "/lab/instagram/open",
            "/pipelines/instagram/status",
            "/pipelines/instagram/run-discover-once",
            "/pipelines/instagram/run-full-pipeline-once",
        }

        self.assertTrue(expected_routes.issubset(routes))


class PipelineValidationTests(unittest.TestCase):
    def _payload(self, *, target_scope: str = "specific_target") -> PipelineActionRequest:
        return PipelineActionRequest(
            platform="instagram",
            account_id=uuid4(),
            target_scope=target_scope,
            target_account_id=uuid4(),
            initial_limits=PipelineLimits(max_scroll=10, stop_after_no_new_items=3, max_posts=30),
            incremental_limits=PipelineLimits(
                max_scroll=5,
                stop_after_no_new_items=2,
                max_new_posts=10,
            ),
            stage_configs=PipelineStageConfigSelection(
                discover_config_id=uuid4(),
                caption_config_id=uuid4(),
                comments_config_id=uuid4(),
                comments_enabled=True,
            ),
        )

    def test_valid_run_once_payload_passes(self) -> None:
        validate_pipeline_payload(
            self._payload(),
            require_specific_target=True,
            require_full_pipeline=True,
        )

    def test_run_once_requires_specific_target_scope(self) -> None:
        with self.assertRaisesRegex(ValueError, "Run Once hanya boleh memakai specific_target."):
            validate_pipeline_payload(
                self._payload(target_scope="all_active_targets"),
                require_specific_target=True,
                require_full_pipeline=True,
            )

    def test_full_pipeline_requires_caption_config(self) -> None:
        payload = self._payload()
        payload.stage_configs.caption_config_id = None

        with self.assertRaisesRegex(ValueError, "Config Job 2 wajib dipilih."):
            validate_pipeline_payload(
                payload,
                require_specific_target=True,
                require_full_pipeline=True,
            )

    def test_run_once_requires_target_selection(self) -> None:
        payload = self._payload()
        payload.target_account_id = None

        with self.assertRaisesRegex(
            ValueError,
            "Pilih registered target account untuk Run Once.",
        ):
            validate_pipeline_payload(
                payload,
                require_specific_target=True,
                require_full_pipeline=False,
            )


class ContentScheduleTests(unittest.TestCase):
    def test_maturity_deadline_keeps_six_hour_delay(self) -> None:
        now = datetime(2026, 7, 3, 8, 0, tzinfo=UTC)

        self.assertEqual(maturity_deadline(now), now + timedelta(hours=6))

    def test_initial_due_at_uses_now_when_content_is_mature(self) -> None:
        now = datetime(2026, 7, 3, 8, 0, tzinfo=UTC)
        published_at = now - timedelta(hours=7)

        self.assertEqual(
            initial_maturity_due_at(
                published_at=published_at,
                first_discovered_at=None,
                now=now,
            ),
            now,
        )

    def test_detail_and_comment_schedule_match_policy_for_new_content(self) -> None:
        now = datetime(2026, 7, 3, 8, 0, tzinfo=UTC)
        published_at = now - timedelta(hours=3)

        self.assertEqual(
            schedule_next_detail_crawl(
                published_at=published_at,
                first_discovered_at=None,
                now=now,
            ),
            (now + timedelta(hours=6), False),
        )
        self.assertEqual(
            schedule_next_comment_crawl(
                published_at=published_at,
                first_discovered_at=None,
                now=now,
            ),
            (now + timedelta(hours=6), False),
        )


if __name__ == "__main__":
    unittest.main()
