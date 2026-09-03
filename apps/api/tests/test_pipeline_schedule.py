import os
import unittest
from datetime import UTC, datetime, timedelta
from unittest.mock import MagicMock, patch
from uuid import uuid4

os.environ.setdefault("AUTH_JWT_SECRET", "test-suite-secret-0123456789abcdef")
os.environ.setdefault("TOTP_ENCRYPTION_KEY", "test-suite-totp-encryption-key-0123456789abcdef")
os.environ.setdefault("API_CORS_ALLOWED_ORIGINS", "http://localhost:5173")

from app.config import Settings
from app.features.pipeline.schemas import (
    PipelineActionRequest,
    PipelineCrawlSettings,
    PipelineLimits,
    PipelineScheduleUpdateRequest,
    PipelineStatusResponse,
    PipelineStageConfigSelection,
)
import app.repositories.pipeline_repository as pipeline_repository_module
from app.repositories.pipeline_repository import DatabasePipelineStore
from app.features.pipeline.service import update_auto_pipeline_schedule
from app.services.pipeline.schedule import next_fixed_time_run_at, parse_fixed_execution_times


class PipelineScheduleHelperTests(unittest.TestCase):
    def test_parse_fixed_execution_times_sorts_and_deduplicates_times(self) -> None:
        times = parse_fixed_execution_times("18:00, 09:00, 12:00, 09:00")

        self.assertEqual([item.strftime("%H:%M") for item in times], ["09:00", "12:00", "18:00"])

    def test_parse_fixed_execution_times_rejects_invalid_time(self) -> None:
        with self.assertRaisesRegex(ValueError, "HH:MM"):
            parse_fixed_execution_times("09:00, 9:30")

        with self.assertRaisesRegex(ValueError, "00:00 sampai 23:59"):
            parse_fixed_execution_times("09:00, 24:00")

    def test_next_fixed_time_uses_application_timezone(self) -> None:
        reference = datetime(2026, 9, 3, 1, 30, tzinfo=UTC)
        times = parse_fixed_execution_times("09:00, 12:00, 18:00")

        next_run = next_fixed_time_run_at(reference, times, "Asia/Jakarta")

        self.assertEqual(next_run, datetime(2026, 9, 3, 2, 0, tzinfo=UTC))

    def test_next_fixed_time_does_not_duplicate_same_execution_time(self) -> None:
        reference = datetime(2026, 9, 3, 2, 0, tzinfo=UTC)
        times = parse_fixed_execution_times("09:00, 12:00, 18:00")

        next_run = next_fixed_time_run_at(reference, times, "Asia/Jakarta")

        self.assertEqual(next_run, datetime(2026, 9, 3, 5, 0, tzinfo=UTC))

    def test_next_fixed_time_wraps_to_next_day(self) -> None:
        reference = datetime(2026, 9, 3, 12, 1, tzinfo=UTC)
        times = parse_fixed_execution_times("09:00, 12:00, 18:00")

        next_run = next_fixed_time_run_at(reference, times, "Asia/Jakarta")

        self.assertEqual(next_run, datetime(2026, 9, 4, 2, 0, tzinfo=UTC))


class PipelineScheduleSettingsTests(unittest.TestCase):
    def _settings(self, **overrides) -> Settings:
        values = {
            "auth_jwt_secret": "test-suite-secret-0123456789abcdef",
            "totp_encryption_key": "test-suite-totp-encryption-key-0123456789abcdef",
            "api_cors_allowed_origins": "http://localhost:5173",
            "_env_file": None,
        }
        values.update(overrides)
        return Settings(**values)

    def test_interval_mode_keeps_existing_interval_config(self) -> None:
        settings = self._settings(schedule_mode="interval", pipeline_auto_interval_hours=6)

        self.assertEqual(settings.schedule_mode, "interval")
        self.assertEqual(settings.pipeline_auto_interval_hours, 6)

    def test_fixed_time_mode_requires_execution_times(self) -> None:
        with self.assertRaisesRegex(ValueError, "SCHEDULE_FIXED_TIMES wajib diisi"):
            self._settings(schedule_mode="fixed_time", schedule_fixed_times="")

    def test_fixed_time_mode_validates_execution_times(self) -> None:
        with self.assertRaisesRegex(ValueError, "SCHEDULE_FIXED_TIMES"):
            self._settings(schedule_mode="fixed_time", schedule_fixed_times="09:00,25:00")


class DatabasePipelineScheduleTests(unittest.TestCase):
    def _payload(self) -> PipelineActionRequest:
        return PipelineActionRequest(
            platform="instagram",
            account_id=uuid4(),
            target_scope="specific_target",
            target_account_id=101,
            crawl_settings=PipelineCrawlSettings(
                max_scroll=10,
                stop_after_no_new_items=3,
                min_delay=1.0,
                max_delay=2.0,
            ),
            initial_limits=PipelineLimits(max_posts=30),
            incremental_limits=PipelineLimits(max_posts=10),
            stage_configs=PipelineStageConfigSelection(
                discover_config_id=uuid4(),
                caption_config_id=uuid4(),
                comments_config_id=uuid4(),
                comments_enabled=True,
            ),
        )

    def test_interval_mode_calculates_next_run_from_interval(self) -> None:
        store = DatabasePipelineStore()
        reference = datetime(2026, 9, 3, 2, 0, tzinfo=UTC)

        with (
            patch.object(pipeline_repository_module.settings, "schedule_mode", "interval"),
            patch.object(pipeline_repository_module.settings, "pipeline_auto_interval_hours", 6),
        ):
            next_run = store._next_auto_run_at(reference)

        self.assertEqual(next_run, reference + timedelta(hours=6))

    def test_fixed_time_mode_calculates_next_run_from_configured_times(self) -> None:
        store = DatabasePipelineStore()
        reference = datetime(2026, 9, 3, 2, 0, tzinfo=UTC)

        with (
            patch.object(pipeline_repository_module.settings, "schedule_mode", "fixed_time"),
            patch.object(pipeline_repository_module.settings, "schedule_fixed_times", "09:00,12:00,18:00"),
            patch.object(pipeline_repository_module.settings, "celery_timezone", "Asia/Jakarta"),
        ):
            next_run = store._next_auto_run_at(reference)

        self.assertEqual(next_run, datetime(2026, 9, 3, 5, 0, tzinfo=UTC))

    @patch("app.repositories.pipeline_repository.db_connection")
    def test_claim_due_auto_run_updates_fixed_time_next_run_once(self, db_connection) -> None:
        connection = MagicMock()
        cursor = MagicMock()
        db_connection.return_value.__enter__.return_value = connection
        connection.cursor.return_value.__enter__.return_value = cursor
        payload = self._payload()
        now = datetime(2026, 9, 3, 2, 0, tzinfo=UTC)
        cursor.fetchone.side_effect = [
            (
                "auto_running",
                now - timedelta(days=1),
                None,
                now,
                "at 09:00, 12:00, 18:00 Asia/Jakarta",
                "Auto Pipeline aktif.",
                payload.model_dump(mode="json"),
                "fixed_time",
                6,
                ["09:00", "12:00", "18:00"],
            ),
            (
                "auto_running",
                now - timedelta(days=1),
                now,
                datetime(2026, 9, 3, 5, 0, tzinfo=UTC),
                "at 09:00, 12:00, 18:00 Asia/Jakarta",
                "Scheduled run dimulai",
                "fixed_time",
                6,
                ["09:00", "12:00", "18:00"],
            ),
        ]

        with (
            patch.object(pipeline_repository_module.settings, "schedule_mode", "fixed_time"),
            patch.object(pipeline_repository_module.settings, "schedule_fixed_times", "09:00,12:00,18:00"),
            patch.object(pipeline_repository_module.settings, "celery_timezone", "Asia/Jakarta"),
            patch("app.repositories.pipeline_repository.datetime") as datetime_mock,
        ):
            datetime_mock.now.return_value = now
            claimed = DatabasePipelineStore().claim_due_auto_run("instagram")

        update_query, params = cursor.execute.call_args_list[1].args
        self.assertIsNotNone(claimed)
        self.assertIn("schedule_fixed_times = %s::text[]", update_query)
        self.assertEqual(params[1], datetime(2026, 9, 3, 5, 0, tzinfo=UTC))
        self.assertEqual(params[3], "fixed_time")
        self.assertEqual(params[4], 6)
        self.assertEqual(params[5], ["09:00", "12:00", "18:00"])
        connection.commit.assert_called_once()

    def test_update_auto_pipeline_schedule_accepts_interval_hours(self) -> None:
        request = PipelineScheduleUpdateRequest(
            schedule_mode="interval",
            schedule_interval_hours=4,
            schedule_fixed_times=["09:00"],
        )

        self.assertEqual(request.schedule_interval_hours, 4)
        self.assertEqual(request.schedule_fixed_times, [])

    @patch("app.features.pipeline.service.pipeline_store.update_auto_schedule")
    def test_update_auto_pipeline_schedule_normalizes_fixed_times(self, update_auto_schedule) -> None:
        expected_status = PipelineStatusResponse(
            mode="stopped",
            interval_label="at 09:00, 12:00, 18:00 Asia/Jakarta",
            schedule_mode="fixed_time",
            schedule_interval_hours=6,
            schedule_fixed_times=["09:00", "12:00", "18:00"],
            schedule_timezone="Asia/Jakarta",
        )
        update_auto_schedule.return_value = expected_status

        response = update_auto_pipeline_schedule(
            "instagram",
            PipelineScheduleUpdateRequest(
                schedule_mode="fixed_time",
                schedule_fixed_times=["18:00", "09:00", "12:00", "09:00"],
            ),
        )

        _, kwargs = update_auto_schedule.call_args
        self.assertEqual(response, expected_status)
        self.assertEqual(kwargs["schedule_mode"], "fixed_time")
        self.assertIsNone(kwargs["interval_hours"])
        self.assertEqual(
            [item.strftime("%H:%M") for item in kwargs["fixed_execution_times"]],
            ["09:00", "12:00", "18:00"],
        )
