import os
from asyncio import run
from datetime import UTC, datetime, timedelta
import unittest
from unittest.mock import MagicMock, Mock, patch
from uuid import uuid4

from fastapi import HTTPException
from fastapi.exceptions import RequestValidationError
from pydantic import ValidationError

os.environ.setdefault("AUTH_JWT_SECRET", "test-suite-secret-0123456789abcdef")
os.environ.setdefault("TOTP_ENCRYPTION_KEY", "test-suite-totp-encryption-key-0123456789abcdef")
os.environ.setdefault("API_CORS_ALLOWED_ORIGINS", "http://localhost:5173")

from app.main import app
from app.clients.worker_client import WorkerClientError, _request_json
from app.features.accounts.schemas import SocialAccountSessionImportRequest
from app.features.admin_settings.schemas import ContentMaturitySettingsUpdateRequest
from app.features.auth.login_throttle import ensure_login_allowed, record_login_failure, reset_login_failures
from app.features.auth.schemas import AuthUserResponse
from app.features.lab.errors import LabConflictError
from app.features.lab.service import ACTIVE_JOB_CONFLICT_DETAIL, ensure_lab_unlocked
from app.features.pipeline.schemas import (
    PipelineActionRequest,
    PipelineCrawlSettings,
    PipelineExecutionSummary,
    PipelineLimits,
    PipelineStatusResponse,
    PipelineStageConfigSelection,
    PipelineStageProgress,
)
from app.features.pipeline.service import run_full_pipeline_once, start_auto_pipeline
from app.features.targets.schemas import SocialTargetAccountResponse
from app.features.users.schemas import UserStatusUpdateRequest
from app.features.users.service import update_user_status
from app.response import (
    http_exception_handler,
    request_validation_exception_handler,
    success_response,
    unhandled_exception_handler,
)
from app.services.content.schedule import (
    calculate_mature_at,
    calculate_maturity_status,
    calculate_next_comment_crawl_at,
    initial_maturity_due_at,
    maturity_deadline,
    schedule_next_detail_crawl,
)
from app.repositories.content_repository import (
    finalize_comment_crawl,
    list_existing_content_urls,
    list_due_comment_contents,
    list_due_detail_contents,
    upsert_comments,
    upsert_post_details,
)
from app.repositories.app_settings_repository import get_content_mature_hours, normalize_content_mature_hours
from app.repositories.job_repository import DatabaseJobStore
from app.repositories.pipeline_repository import DatabasePipelineStore
from app.services.pipeline.validation import validate_pipeline_payload
from app.services.pipeline.execution import (
    comment_execution_options as _comment_execution_options,
    continue_full_pipeline_once,
    discover_execution_options as _discover_execution_options,
    execute_full_pipeline_once,
    followup_content_limit as _followup_content_limit,
    _new_discovered_rows,
    try_finalize_issue_detection_cycle,
    try_finalize_pipeline_cycle,
)
from app.services.pipeline.scheduler import run_due_auto_pipeline_for_platform


class ApiRouteContractTests(unittest.TestCase):
    def test_core_routes_are_registered(self) -> None:
        routes = {route.path for route in app.routes}

        expected_routes = {
            "/auth/bootstrap",
            "/auth/login",
            "/auth/logout",
            "/auth/me",
            "/auth/refresh",
            "/admin/settings",
            "/admin/settings/content-maturity",
            "/health",
            "/social-platforms",
            "/social-accounts",
            "/social-target-accounts",
            "/social-extraction-configs",
            "/jobs",
            "/users",
            "/lab/instagram/status",
            "/lab/instagram/open",
            "/lab/instagram/scroll-auto",
            "/lab/instagram/scroll-auto/stop",
            "/pipelines/instagram/status",
            "/pipelines/instagram/run-discover-once",
            "/pipelines/instagram/run-full-pipeline-once",
            "/pipelines/instagram/auto/start",
            "/pipelines/instagram/auto/stop",
            "/pipelines/instagram/auto/schedule",
        }

        self.assertTrue(expected_routes.issubset(routes))


class ApiErrorResponseContractTests(unittest.TestCase):
    def test_http_exception_uses_standard_error_envelope(self) -> None:
        request = Mock(method="GET")
        request.url.path = "/social-accounts"
        response = run(
            http_exception_handler(
                request,
                HTTPException(status_code=400, detail="Unsupported platform: unknown"),
            )
        )

        self.assertEqual(response.status_code, 400)
        payload = response.body.decode("utf-8")
        self.assertIn('"success":false', payload)
        self.assertIn('"message":"Unsupported platform: unknown"', payload)
        self.assertIn('"data":null', payload)
        self.assertIn('"meta":null', payload)
        self.assertIn('"errors":null', payload)

    def test_validation_error_uses_standard_error_envelope(self) -> None:
        request = Mock(method="POST")
        request.url.path = "/auth/login"
        response = run(
            request_validation_exception_handler(
                request,
                RequestValidationError(
                    [
                        {
                            "type": "missing",
                            "loc": ("body", "email"),
                            "msg": "Field required",
                            "input": {},
                        },
                        {
                            "type": "missing",
                            "loc": ("body", "password"),
                            "msg": "Field required",
                            "input": {},
                        },
                    ]
                ),
            )
        )

        self.assertEqual(response.status_code, 422)
        payload = response.body.decode("utf-8")
        self.assertIn('"success":false', payload)
        self.assertIn('"message":"Validasi gagal"', payload)
        self.assertIn('"field":"email"', payload)
        self.assertIn('"field":"password"', payload)
        self.assertIn('"code":"VALIDATION_ERROR"', payload)

    def test_unhandled_exception_hides_internal_details(self) -> None:
        request = Mock(method="GET")
        request.url.path = "/__tests/unhandled-error"
        logger = Mock()
        response = run(
            unhandled_exception_handler(
                request,
                RuntimeError("database exploded"),
                logger=logger,
            )
        )

        self.assertEqual(response.status_code, 500)
        payload = response.body.decode("utf-8")
        self.assertIn('"message":"Terjadi kesalahan pada server."', payload)
        self.assertIn('"code":"INTERNAL_SERVER_ERROR"', payload)
        self.assertNotIn("database exploded", payload)
        logger.exception.assert_called_once()


class ApiSuccessResponseContractTests(unittest.TestCase):
    def test_success_response_uses_standard_success_envelope(self) -> None:
        response = success_response({"status": "ok"}, message="Berhasil.")

        self.assertEqual(response.status_code, 200)
        payload = response.body.decode("utf-8")
        self.assertIn('"success":true', payload)
        self.assertIn('"message":"Berhasil."', payload)
        self.assertIn('"data":{"status":"ok"}', payload)
        self.assertIn('"meta":null', payload)
        self.assertIn('"errors":null', payload)

    def test_root_route_is_registered(self) -> None:
        routes = {route.path for route in app.routes}
        self.assertIn("/", routes)

    def test_openapi_documents_success_envelope_for_auth_login(self) -> None:
        schema = app.openapi()

        login_response_schema = schema["paths"]["/auth/login"]["post"]["responses"]["200"]["content"][
            "application/json"
        ]["schema"]
        validation_response_schema = schema["paths"]["/auth/login"]["post"]["responses"]["422"]["content"][
            "application/json"
        ]["schema"]

        login_response_ref = login_response_schema["$ref"]
        self.assertTrue(login_response_ref.startswith("#/components/schemas/ApiSuccessResponse_"))
        self.assertIn("AuthTokenResponse", login_response_ref)
        self.assertIn("AuthTwoFactorRequiredResponse", login_response_ref)
        self.assertEqual(
            validation_response_schema["$ref"],
            "#/components/schemas/ApiErrorResponse",
        )

    def test_openapi_documents_success_envelope_for_lab_status(self) -> None:
        schema = app.openapi()

        lab_response_schema = schema["paths"]["/lab/instagram/status"]["get"]["responses"]["200"]["content"][
            "application/json"
        ]["schema"]

        self.assertEqual(
            lab_response_schema["$ref"],
            "#/components/schemas/ApiSuccessResponse_dict_str__Any__",
        )


class UserManagementServiceTests(unittest.TestCase):
    def _user(self, *, is_active: bool = True) -> AuthUserResponse:
        now = datetime(2026, 7, 3, 8, 0, tzinfo=UTC)
        return AuthUserResponse(
            id=uuid4(),
            email="admin@example.com",
            display_name="Admin",
            role="admin",
            is_active=is_active,
            last_login_at=None,
            created_at=now,
            updated_at=now,
        )

    @patch("app.features.users.service.user_repository.count_active_users_by_role")
    @patch("app.features.users.service.user_repository.get_user_by_id")
    def test_cannot_disable_last_active_admin(self, get_user_by_id, count_active_users_by_role) -> None:
        current_user = self._user()
        get_user_by_id.return_value = current_user
        count_active_users_by_role.return_value = 1

        with self.assertRaisesRegex(HTTPException, "Admin aktif terakhir tidak bisa dinonaktifkan."):
            update_user_status(
                current_user.id,
                UserStatusUpdateRequest(is_active=False),
                current_user,
            )


class AdminSettingsTests(unittest.TestCase):
    def test_content_mature_hours_validation_accepts_supported_range(self) -> None:
        payload = ContentMaturitySettingsUpdateRequest(content_mature_hours=2)

        self.assertEqual(payload.content_mature_hours, 2)

    def test_content_mature_hours_validation_rejects_out_of_range_values(self) -> None:
        with self.assertRaises(ValidationError):
            ContentMaturitySettingsUpdateRequest(content_mature_hours=0)

        with self.assertRaises(ValidationError):
            ContentMaturitySettingsUpdateRequest(content_mature_hours=25)

    def test_content_mature_hours_repository_reads_database_value(self) -> None:
        cursor = MagicMock()
        cursor.fetchone.return_value = ("4",)

        self.assertEqual(get_content_mature_hours(cursor), 4)

    def test_content_mature_hours_repository_falls_back_to_config_default(self) -> None:
        cursor = MagicMock()
        cursor.fetchone.return_value = None

        self.assertEqual(get_content_mature_hours(cursor), 2)

    def test_content_mature_hours_repository_rejects_invalid_values(self) -> None:
        with self.assertRaisesRegex(ValueError, "rentang 1 sampai 24"):
            normalize_content_mature_hours(25)


class LoginThrottleTests(unittest.TestCase):
    @patch("app.features.auth.login_throttle.login_throttle_repository.clear_login_throttle")
    def test_reset_login_failures_clears_email_and_ip(self, clear_login_throttle) -> None:
        reset_login_failures("admin@example.com", "10.0.0.1")

        self.assertEqual(clear_login_throttle.call_count, 2)

    @patch("app.features.auth.login_throttle.login_throttle_repository.get_login_throttle")
    @patch("app.features.auth.login_throttle.login_throttle_repository.upsert_login_throttle")
    def test_record_login_failure_returns_lockout_when_threshold_reached(
        self,
        upsert_login_throttle,
        get_login_throttle,
    ) -> None:
        now = datetime.now(UTC)
        get_login_throttle.return_value = {
            "failure_count": 4,
            "last_failed_at": now,
            "locked_until": None,
        }

        locked_until = record_login_failure("admin@example.com", "10.0.0.1")

        self.assertIsNotNone(locked_until)
        self.assertEqual(upsert_login_throttle.call_count, 2)

    @patch("app.features.auth.login_throttle.login_throttle_repository.get_login_throttle")
    def test_ensure_login_allowed_raises_when_locked(self, get_login_throttle) -> None:
        get_login_throttle.return_value = {
            "failure_count": 5,
            "last_failed_at": datetime.now(UTC),
            "locked_until": datetime.now(UTC) + timedelta(minutes=5),
        }

        with self.assertRaises(HTTPException) as context:
            ensure_login_allowed("admin@example.com", "10.0.0.1")

        self.assertEqual(context.exception.status_code, 429)


class SocialAccountSessionImportRequestTests(unittest.TestCase):
    def test_session_import_request_accepts_sessionid_and_cookie_header(self) -> None:
        payload = SocialAccountSessionImportRequest(
            sessionid="abc123",
            cookie_header="sessionid=abc123; csrftoken=csrf456",
        )

        self.assertEqual(payload.sessionid, "abc123")
        self.assertIn("csrftoken=csrf456", payload.cookie_header or "")


class PipelineValidationTests(unittest.TestCase):
    def _payload(self, *, target_scope: str = "specific_target") -> PipelineActionRequest:
        return PipelineActionRequest(
            platform="instagram",
            account_id=uuid4(),
            target_scope=target_scope,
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

    def test_valid_run_once_payload_passes(self) -> None:
        validate_pipeline_payload(
            self._payload(),
            require_full_pipeline=True,
        )

    def test_payload_requires_at_least_one_target(self) -> None:
        with self.assertRaisesRegex(ValueError, "Pilih minimal satu registered target account."):
            validate_pipeline_payload(
                self._payload(target_scope="all_active_targets").model_copy(
                    update={"target_account_id": None, "target_account_ids": []}
                ),
                require_full_pipeline=True,
            )

    def test_full_pipeline_requires_caption_config(self) -> None:
        payload = self._payload()
        payload.stage_configs.caption_config_id = None

        with self.assertRaisesRegex(ValueError, "Config Job 2 wajib dipilih."):
            validate_pipeline_payload(
                payload,
                require_full_pipeline=True,
            )


class AutoPipelineServiceTests(unittest.TestCase):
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

    @patch("app.features.pipeline.service.pipeline_store.start_auto")
    def test_start_auto_pipeline_persists_auto_payload(self, start_auto) -> None:
        payload = self._payload()

        start_auto_pipeline(payload)

        _, kwargs = start_auto.call_args
        self.assertEqual(kwargs["auto_payload"], payload)
        self.assertEqual(kwargs["message"], "Auto Pipeline aktif dan siap memproses target yang dipilih.")

    def test_manual_activity_keeps_auto_mode_when_schedule_exists(self) -> None:
        store = DatabasePipelineStore()
        now = datetime.now(UTC)
        current = PipelineStatusResponse(
            mode="manual",
            started_at=now - timedelta(hours=12),
            last_scheduled_run_at=now - timedelta(hours=6),
            next_scheduled_run_at=now + timedelta(hours=6),
            interval_label="every 6 hours",
            message="Auto Pipeline aktif.",
        )

        with (
            patch.object(store, "get_status", return_value=current),
            patch.object(store, "_upsert_status", side_effect=lambda _platform, status: status) as upsert_status,
        ):
            status = store.mark_manual_activity("instagram", "Run Full Pipeline Once masuk queue.")

        self.assertEqual(status.mode, "auto_running")
        self.assertEqual(status.next_scheduled_run_at, current.next_scheduled_run_at)
        self.assertEqual(status.message, "Run Full Pipeline Once masuk queue.")
        upsert_status.assert_called_once()

    def test_mark_error_keeps_auto_mode_when_schedule_exists(self) -> None:
        store = DatabasePipelineStore()
        now = datetime.now(UTC)
        current = PipelineStatusResponse(
            mode="auto_running",
            started_at=now - timedelta(hours=12),
            last_scheduled_run_at=now - timedelta(hours=6),
            next_scheduled_run_at=now + timedelta(hours=6),
            interval_label="every 6 hours",
            message="Auto Pipeline aktif.",
        )

        with (
            patch.object(store, "get_status", return_value=current),
            patch.object(store, "_upsert_status", side_effect=lambda _platform, status: status) as upsert_status,
        ):
            status = store.mark_error("instagram", "Worker request timed out after 900 seconds")

        self.assertEqual(status.mode, "auto_running")
        self.assertEqual(status.next_scheduled_run_at, current.next_scheduled_run_at)
        self.assertEqual(status.message, "Worker request timed out after 900 seconds")
        upsert_status.assert_called_once()

    @patch("app.repositories.pipeline_repository.db_connection")
    def test_claim_due_auto_run_recovers_error_status_with_schedule(self, db_connection) -> None:
        connection = MagicMock()
        cursor = MagicMock()
        db_connection.return_value.__enter__.return_value = connection
        connection.cursor.return_value.__enter__.return_value = cursor
        payload = self._payload()
        now = datetime.now(UTC)
        cursor.fetchone.side_effect = [
            (
                "auto_running",
                now - timedelta(days=1),
                None,
                now - timedelta(minutes=1),
                "every 6 hours",
                "Auto Pipeline aktif.",
                payload.model_dump(mode="json"),
                "interval",
                6,
                [],
            ),
            (
                "auto_running",
                now - timedelta(days=1),
                now,
                now + timedelta(hours=6),
                "every 6 hours",
                "Scheduled run dimulai",
                "interval",
                6,
                [],
            ),
        ]

        claimed = DatabasePipelineStore().claim_due_auto_run("instagram")

        select_query, select_params = cursor.execute.call_args_list[0].args
        update_query, update_params = cursor.execute.call_args_list[1].args
        self.assertIsNotNone(claimed)
        self.assertIn("for update", select_query.lower())
        self.assertIn("mode in ('auto_running', 'error')", select_query.lower())
        self.assertIn("set mode = 'auto_running'", update_query.lower())
        self.assertEqual(select_params[0], "instagram")
        self.assertEqual(update_params[8], "instagram")
        connection.commit.assert_called_once()


class ManualPipelineQueueDispatchTests(unittest.TestCase):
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

    def _summary(self) -> PipelineExecutionSummary:
        now = datetime.now(UTC)
        return PipelineExecutionSummary(
            job_id=uuid4(),
            execution_type="manual_once",
            job_type="full_pipeline",
            target_account="Target",
            status="running",
            started_at=now,
            finished_at=None,
            duration=None,
            error_message=None,
            stage_progress=PipelineStageProgress(),
            found=None,
            new=None,
            processed=0,
            failed=0,
        )

    @patch("app.features.pipeline.service.enqueue_continue_full_pipeline")
    @patch("app.features.pipeline.service.submit_full_pipeline_once")
    @patch("app.features.pipeline.service.pipeline_store.mark_manual_activity")
    @patch("app.features.pipeline.service.pipeline_store.list_active_target_execution_ids")
    @patch("app.features.pipeline.service.resolve_targets")
    def test_run_full_pipeline_once_enqueues_celery_task(
        self,
        resolve_targets,
        list_active_target_execution_ids,
        mark_manual_activity,
        submit_full_pipeline_once,
        enqueue_continue_full_pipeline,
    ) -> None:
        payload = self._payload()
        summary = self._summary()
        now = datetime.now(UTC)
        resolve_targets.return_value = [
            SocialTargetAccountResponse(
                id=101,
                platform="instagram",
                label="Target",
                username="target",
                target_url="https://instagram.com/target/",
                is_active=True,
                last_crawled_at=None,
                created_at=now,
                updated_at=now,
            )
        ]
        list_active_target_execution_ids.return_value = []
        submit_full_pipeline_once.return_value = summary

        result = run_full_pipeline_once(payload)

        self.assertEqual(result.items, [summary])
        self.assertEqual(result.total_targets, 1)
        mark_manual_activity.assert_called_once_with("instagram", "Run Full Pipeline Once masuk queue.")
        cycle_id = submit_full_pipeline_once.call_args.kwargs["cycle_id"]
        enqueue_continue_full_pipeline.assert_called_once_with(
            payload,
            execution_id=str(summary.job_id),
            started_at=summary.started_at,
            cycle_id=str(cycle_id),
        )


class ContentScheduleTests(unittest.TestCase):
    def test_maturity_deadline_uses_default_two_hour_delay(self) -> None:
        now = datetime(2026, 7, 3, 8, 0, tzinfo=UTC)

        self.assertEqual(maturity_deadline(now), now + timedelta(hours=2))

    def test_maturity_deadline_accepts_configured_delay(self) -> None:
        now = datetime(2026, 7, 3, 8, 0, tzinfo=UTC)

        self.assertEqual(maturity_deadline(now, maturity_hours=4), now + timedelta(hours=4))

    def test_calculate_mature_at_returns_none_without_published_at(self) -> None:
        self.assertIsNone(calculate_mature_at(None))

    def test_calculate_maturity_status_tracks_unknown_immature_and_mature(self) -> None:
        now = datetime(2026, 7, 3, 8, 0, tzinfo=UTC)

        self.assertEqual(calculate_maturity_status(None, now), "UNKNOWN")
        self.assertEqual(
            calculate_maturity_status(now - timedelta(hours=1), now),
            "IMMATURE",
        )
        self.assertEqual(
            calculate_maturity_status(now - timedelta(hours=3), now),
            "MATURE",
        )

    def test_initial_due_at_uses_now_when_content_is_mature(self) -> None:
        now = datetime(2026, 7, 3, 8, 0, tzinfo=UTC)
        published_at = now - timedelta(hours=3)

        self.assertEqual(
            initial_maturity_due_at(
                published_at=published_at,
                first_discovered_at=None,
                now=now,
            ),
            now,
        )

    def test_next_comment_crawl_at_falls_back_to_first_discovered_at(self) -> None:
        now = datetime(2026, 7, 3, 8, 0, tzinfo=UTC)
        first_discovered_at = now - timedelta(hours=2)

        self.assertIsNone(calculate_next_comment_crawl_at(None, first_discovered_at, now))

    def test_detail_schedule_retries_unknown_content_in_thirty_minutes(self) -> None:
        now = datetime(2026, 7, 3, 8, 0, tzinfo=UTC)

        self.assertEqual(
            schedule_next_detail_crawl(
                published_at=None,
                first_discovered_at=None,
                now=now,
            ),
            (now + timedelta(minutes=30), False),
        )

    def test_immature_content_uses_mature_at_for_next_detail_and_comment_crawl(self) -> None:
        now = datetime(2026, 7, 3, 8, 0, tzinfo=UTC)
        published_at = now - timedelta(hours=1)
        mature_at = published_at + timedelta(hours=2)

        self.assertEqual(
            schedule_next_detail_crawl(
                published_at=published_at,
                first_discovered_at=None,
                now=now,
            ),
            (mature_at, False),
        )
        self.assertEqual(
            calculate_next_comment_crawl_at(published_at, None, now),
            mature_at,
        )


class PipelineOrchestratorOptionTests(unittest.TestCase):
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

    def test_discover_execution_options_use_initial_limits_for_first_crawl(self) -> None:
        payload = self._payload()
        target = SocialTargetAccountResponse(
            id=101,
            platform="instagram",
            label="Target",
            username="target",
            target_url="https://instagram.com/target",
            is_active=True,
            last_crawled_at=None,
            created_at=datetime.now(UTC),
            updated_at=datetime.now(UTC),
        )

        options = _discover_execution_options(payload, target, target_account_id=payload.target_account_id)

        self.assertEqual(options["max_scroll"], payload.crawl_settings.max_scroll)
        self.assertEqual(options["max_posts"], payload.initial_limits.max_posts)
        self.assertEqual(
            options["stop_after_no_new_items"],
            payload.crawl_settings.stop_after_no_new_items,
        )
        self.assertEqual(options["min_delay"], payload.crawl_settings.min_delay)
        self.assertEqual(options["max_delay"], payload.crawl_settings.max_delay)
        self.assertNotIn("max_new_posts", options)

    def test_discover_execution_options_use_incremental_limits_for_recrawl(self) -> None:
        payload = self._payload()
        target = SocialTargetAccountResponse(
            id=101,
            platform="instagram",
            label="Target",
            username="target",
            target_url="https://instagram.com/target",
            is_active=True,
            last_crawled_at=datetime.now(UTC),
            created_at=datetime.now(UTC),
            updated_at=datetime.now(UTC),
        )

        options = _discover_execution_options(
            payload,
            target,
            target_account_id=payload.target_account_id,
        )

        self.assertEqual(options["max_scroll"], payload.crawl_settings.max_scroll)
        self.assertEqual(options["max_posts"], payload.incremental_limits.max_posts + 15)
        self.assertNotIn("max_new_posts", options)
        self.assertNotIn("stop_after_existing_items", options)
        self.assertNotIn("known_post_urls", options)

    def test_new_discovered_rows_checks_only_candidate_urls(self) -> None:
        rows = [
            {"post_url": "https://instagram.com/p/abc"},
            {"post_url": "https://instagram.com/p/def"},
            {"post_url": ""},
        ]

        with patch(
            "app.services.pipeline.execution.list_existing_content_urls",
            return_value={"https://instagram.com/p/abc"},
        ) as list_existing:
            new_rows, existing_count = _new_discovered_rows(
                platform="instagram",
                target_account_id=101,
                rows=rows,
            )

        list_existing.assert_called_once_with(
            "instagram",
            ["https://instagram.com/p/abc", "https://instagram.com/p/def", ""],
            target_account_id=101,
        )
        self.assertEqual(new_rows, [{"post_url": "https://instagram.com/p/def"}, {"post_url": ""}])
        self.assertEqual(existing_count, 1)

    def test_comment_execution_options_use_configured_target_cap(self) -> None:
        payload = self._payload()

        with patch("app.services.pipeline.execution.settings.pipeline_max_comment_crawl_target", 250):
            options = _comment_execution_options(payload, comment_count=1200)

        self.assertEqual(options["target_comment_count"], 250)
        self.assertEqual(options["max_scroll"], payload.crawl_settings.max_scroll)

    def test_comment_execution_options_keep_smaller_comment_count(self) -> None:
        payload = self._payload()

        with patch("app.services.pipeline.execution.settings.pipeline_max_comment_crawl_target", 250):
            options = _comment_execution_options(payload, comment_count=80)

        self.assertEqual(options["target_comment_count"], 80)

    def test_followup_limit_uses_discovered_count_when_available(self) -> None:
        self.assertEqual(_followup_content_limit(12), 12)
        self.assertEqual(_followup_content_limit(0), 0)

    @patch("app.services.pipeline.execution.try_finalize_pipeline_cycle")
    @patch("app.services.pipeline.execution._run_full_pipeline_once")
    def test_scheduled_continue_does_not_mark_platform_error(
        self,
        _run_full_pipeline_once,
        try_finalize_pipeline_cycle,
    ) -> None:
        payload = self._payload()
        cycle_id = uuid4()
        execution_id = uuid4()
        queued_at = datetime.now(UTC) - timedelta(minutes=41)

        continue_full_pipeline_once(
            payload,
            execution_id,
            queued_at,
            cycle_id=cycle_id,
            execution_type="scheduled",
            mark_manual_activity=False,
        )

        self.assertGreater(_run_full_pipeline_once.call_args.kwargs["started_at"], queued_at)
        self.assertFalse(_run_full_pipeline_once.call_args.kwargs["mark_platform_error"])
        try_finalize_pipeline_cycle.assert_called_once_with(cycle_id, "instagram")

    @patch("app.services.pipeline.execution.pipeline_store.mark_manual_activity")
    @patch("app.services.pipeline.execution.update_target_account_last_crawled_at")
    @patch("app.services.pipeline.execution.persist_execution")
    @patch("app.services.pipeline.execution._run_stage3_comments")
    @patch("app.services.pipeline.execution._run_stage2_details")
    @patch("app.services.pipeline.execution._run_stage1_discover")
    @patch("app.services.pipeline.execution.resolve_targets")
    def test_comments_stage_off_does_not_enter_job3(
        self,
        resolve_targets,
        _run_stage1_discover,
        _run_stage2_details,
        _run_stage3_comments,
        persist_execution,
        _update_target_account_last_crawled_at,
        _mark_manual_activity,
    ) -> None:
        payload = self._payload()
        now = datetime.now(UTC)
        target = SocialTargetAccountResponse(
            id=101,
            platform="instagram",
            label="Target",
            username="target",
            target_url="https://instagram.com/target",
            is_active=True,
            comments_enabled=False,
            last_crawled_at=None,
            created_at=now,
            updated_at=now,
        )
        resolve_targets.return_value = [target]
        persist_execution.side_effect = lambda **kwargs: kwargs["summary"]
        _run_stage1_discover.return_value = (
            Mock(error=None, status="succeeded"),
            {"new": 1, "existing": 0, "processed": 1},
            1,
            now,
            now,
        )
        _run_stage2_details.return_value = (0, 0, 0, [], now, now)

        summary = execute_full_pipeline_once(payload)

        _run_stage3_comments.assert_not_called()
        self.assertIsNone(summary.stage_progress.job_3)

class AutoPipelineSchedulerTests(unittest.TestCase):
    def _payload(self) -> PipelineActionRequest:
        return PipelineActionRequest(
            platform="instagram",
            account_id=uuid4(),
            target_scope="all_active_targets",
            target_account_id=None,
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

    def _target(self, target_id: int, username: str) -> SocialTargetAccountResponse:
        now = datetime.now(UTC)
        return SocialTargetAccountResponse(
            id=target_id,
            platform="instagram",
            label=username,
            username=username,
            target_url=f"https://instagram.com/{username}/",
            is_active=True,
            last_crawled_at=None,
            created_at=now,
            updated_at=now,
        )

    def _summary(self, *, status: str) -> PipelineExecutionSummary:
        return PipelineExecutionSummary(
            job_id=uuid4(),
            execution_type="scheduled",
            job_type="full_pipeline",
            target_account="Target",
            status=status,
            started_at=datetime.now(UTC),
            finished_at=datetime.now(UTC),
            duration="1d",
            error_message=None,
            stage_progress=PipelineStageProgress(),
            found=1,
            new=1,
            processed=1,
            failed=0 if status == "succeeded" else 1,
        )

    @patch("app.services.pipeline.scheduler.pipeline_store.finish_auto_run")
    @patch("app.tasks.pipeline.enqueue_scheduled_full_pipeline")
    @patch("app.services.pipeline.scheduler.submit_full_pipeline_once")
    @patch("app.services.pipeline.scheduler.pipeline_store.get_status")
    @patch("app.services.pipeline.scheduler.resolve_targets")
    @patch("app.services.pipeline.scheduler.pipeline_store.list_active_target_execution_ids")
    @patch("app.services.pipeline.scheduler.pipeline_store.claim_due_auto_run")
    def test_scheduler_runs_each_active_target(
        self,
        claim_due_auto_run,
        list_active_target_execution_ids,
        resolve_targets,
        get_status,
        submit_full_pipeline_once,
        enqueue_scheduled_full_pipeline,
        finish_auto_run,
    ) -> None:
        payload = self._payload()
        claim_due_auto_run.return_value = (Mock(), payload)
        list_active_target_execution_ids.return_value = []
        resolve_targets.return_value = [
            self._target(11, "alpha"),
            self._target(12, "beta"),
        ]
        get_status.return_value = Mock(mode="auto_running")
        submit_full_pipeline_once.side_effect = [
            self._summary(status="succeeded"),
            self._summary(status="failed"),
        ]

        handled = run_due_auto_pipeline_for_platform("instagram")

        self.assertTrue(handled)
        self.assertEqual(submit_full_pipeline_once.call_count, 2)
        first_payload = submit_full_pipeline_once.call_args_list[0].args[0]
        second_payload = submit_full_pipeline_once.call_args_list[1].args[0]
        self.assertEqual(first_payload.target_scope, "specific_target")
        self.assertEqual(first_payload.target_account_id, 11)
        self.assertEqual(second_payload.target_account_id, 12)
        self.assertEqual(enqueue_scheduled_full_pipeline.call_count, 2)
        finish_auto_run.assert_called_once()
        self.assertIn("dispatched 2 target(s)", finish_auto_run.call_args.kwargs["message"])

    @patch("app.services.pipeline.scheduler.pipeline_store.finish_auto_run")
    @patch("app.tasks.pipeline.enqueue_scheduled_full_pipeline")
    @patch("app.services.pipeline.scheduler.submit_full_pipeline_once")
    @patch("app.services.pipeline.scheduler.pipeline_store.get_status")
    @patch("app.services.pipeline.scheduler.resolve_targets")
    @patch("app.services.pipeline.scheduler.pipeline_store.list_active_target_execution_ids")
    @patch("app.services.pipeline.scheduler.pipeline_store.claim_due_auto_run")
    def test_scheduler_stops_dispatching_when_auto_mode_is_stopped(
        self,
        claim_due_auto_run,
        list_active_target_execution_ids,
        resolve_targets,
        get_status,
        submit_full_pipeline_once,
        enqueue_scheduled_full_pipeline,
        finish_auto_run,
    ) -> None:
        payload = self._payload()
        claim_due_auto_run.return_value = (Mock(), payload)
        list_active_target_execution_ids.return_value = []
        resolve_targets.return_value = [
            self._target(11, "alpha"),
            self._target(12, "beta"),
        ]
        get_status.side_effect = [Mock(mode="auto_running"), Mock(mode="stopped")]
        submit_full_pipeline_once.return_value = self._summary(status="succeeded")

        handled = run_due_auto_pipeline_for_platform("instagram")

        self.assertTrue(handled)
        self.assertEqual(submit_full_pipeline_once.call_count, 1)
        self.assertEqual(enqueue_scheduled_full_pipeline.call_count, 1)
        finish_auto_run.assert_called_once()


class CommentCrawlCandidateSelectionTests(unittest.TestCase):
    def _mock_cursor(self, db_connection):
        connection = MagicMock()
        cursor = MagicMock()
        cursor.fetchone.return_value = None
        cursor.fetchall.return_value = []
        db_connection.return_value.__enter__.return_value = connection
        connection.cursor.return_value.__enter__.return_value = cursor
        return cursor

    @patch("app.repositories.content_repository.db_connection")
    def test_existing_content_url_lookup_is_bounded_to_candidate_urls(self, db_connection) -> None:
        cursor = self._mock_cursor(db_connection)
        cursor.fetchall.return_value = [("https://instagram.com/p/abc",)]

        existing = list_existing_content_urls(
            "instagram",
            ["https://instagram.com/p/abc", "https://instagram.com/p/def"],
            target_account_id=101,
            batch_size=500,
        )

        sql, params = cursor.execute.call_args.args
        self.assertIn("content_url = any(%s::text[])", sql)
        self.assertEqual(params[3], ["https://instagram.com/p/abc", "https://instagram.com/p/def"])
        self.assertEqual(existing, {"https://instagram.com/p/abc"})

    @patch("app.repositories.content_repository.db_connection")
    def test_all_mode_keeps_threshold_filter_disabled(self, db_connection) -> None:
        cursor = self._mock_cursor(db_connection)

        list_due_comment_contents(
            "instagram",
            limit=10,
            target_account_id=101,
            comments_crawl_mode="ALL",
            comments_min_count=500,
        )

        sql, params = cursor.execute.call_args[0]
        self.assertIn("%s::text <> 'MIN_COMMENT_COUNT'", sql)
        self.assertIn("comment_count >= %s::integer", sql)
        self.assertIn("SKIPPED", params[4])
        self.assertEqual(params[5], "ALL")
        self.assertEqual(params[6], 500)

    @patch("app.repositories.content_repository.db_connection")
    def test_minimum_mode_uses_inclusive_comment_count_threshold(self, db_connection) -> None:
        cursor = self._mock_cursor(db_connection)

        list_due_comment_contents(
            "instagram",
            limit=10,
            target_account_id=101,
            comments_crawl_mode="MIN_COMMENT_COUNT",
            comments_min_count=500,
        )

        sql, params = cursor.execute.call_args[0]
        self.assertIn("or comment_count >= %s::integer", sql)
        self.assertEqual(params[5], "MIN_COMMENT_COUNT")
        self.assertEqual(params[6], 500)

    @patch("app.repositories.content_repository.db_connection")
    def test_minimum_mode_does_not_mark_below_threshold_posts_processed(self, db_connection) -> None:
        cursor = self._mock_cursor(db_connection)

        list_due_comment_contents(
            "instagram",
            limit=10,
            target_account_id=101,
            comments_crawl_mode="MIN_COMMENT_COUNT",
            comments_min_count=500,
        )

        self.assertEqual(cursor.execute.call_count, 2)
        self.assertIn("select id, target_account_id, content_url", cursor.execute.call_args[0][0])


class DetailCrawlCandidateSelectionTests(unittest.TestCase):
    @patch("app.repositories.content_repository.get_content_mature_hours", return_value=4)
    @patch("app.repositories.content_repository.db_connection")
    def test_immature_detail_candidates_use_runtime_maturity_setting(
        self,
        db_connection,
        get_content_mature_hours_mock,
    ) -> None:
        connection = MagicMock()
        cursor = MagicMock()
        cursor.fetchall.return_value = []
        db_connection.return_value.__enter__.return_value = connection
        connection.cursor.return_value.__enter__.return_value = cursor

        list_due_detail_contents("instagram", limit=10, target_account_id=101)

        sql, params = cursor.execute.call_args[0]
        self.assertIn("published_at + (%s::integer * interval '1 hour') <= now()", sql)
        self.assertEqual(params[2], 4)
        self.assertEqual(params[3], 4)
        get_content_mature_hours_mock.assert_called_once_with(cursor)


class CommentCrawlFinalizationTests(unittest.TestCase):
    @patch(
        "app.repositories.content_repository._schedule_next_comment_crawl",
        return_value=(datetime(2026, 7, 3, 9, 0, tzinfo=UTC), False),
    )
    @patch("app.repositories.content_repository.db_connection")
    def test_target_extracted_row_count_reached_marks_comment_crawl_done(
        self,
        db_connection,
        _schedule_next_comment_crawl,
    ) -> None:
        connection = MagicMock()
        cursor = MagicMock()
        db_connection.return_value.__enter__.return_value = connection
        connection.cursor.return_value.__enter__.return_value = cursor
        cursor.fetchone.return_value = (
            datetime(2026, 7, 2, 12, 0, tzinfo=UTC),
            datetime(2026, 7, 2, 12, 30, tzinfo=UTC),
            990,
            0,
            "DONE",
        )

        finalize_comment_crawl(
            platform="instagram",
            content_id=12,
            collected_comments=995,
            target_comments=1300,
            status_reason="target_extracted_row_count_reached",
        )

        _, update_args = cursor.execute.call_args_list[1][0]
        self.assertEqual(update_args[0], 995)
        self.assertEqual(update_args[1], "DONE")
        self.assertEqual(update_args[2], "target_extracted_row_count_reached")
        self.assertEqual(update_args[3], 0)
        self.assertIsNone(update_args[5])
        self.assertEqual(update_args[6], True)
        connection.commit.assert_called()

    @patch(
        "app.repositories.content_repository._schedule_next_comment_crawl",
        return_value=(datetime(2026, 7, 3, 9, 0, tzinfo=UTC), False),
    )
    @patch("app.repositories.content_repository.db_connection")
    def test_target_count_reached_without_saved_progress_marks_comment_crawl_failed(
        self,
        db_connection,
        _schedule_next_comment_crawl,
    ) -> None:
        connection = MagicMock()
        cursor = MagicMock()
        db_connection.return_value.__enter__.return_value = connection
        connection.cursor.return_value.__enter__.return_value = cursor
        cursor.fetchone.return_value = (
            datetime(2026, 7, 2, 12, 0, tzinfo=UTC),
            datetime(2026, 7, 2, 12, 30, tzinfo=UTC),
            995,
            0,
            "DONE",
        )

        finalize_comment_crawl(
            platform="instagram",
            content_id=12,
            collected_comments=995,
            target_comments=1300,
            status_reason="target_extracted_row_count_reached",
        )

        _, update_args = cursor.execute.call_args_list[1][0]
        self.assertEqual(update_args[0], 995)
        self.assertEqual(update_args[1], "FAILED")
        self.assertEqual(update_args[2], "target_count_reached_without_saved_progress")
        self.assertEqual(update_args[3], 1)
        self.assertIsNone(update_args[5])
        self.assertEqual(update_args[6], False)
        connection.commit.assert_called()

    @patch(
        "app.repositories.content_repository._schedule_next_comment_crawl",
        return_value=(datetime(2026, 7, 3, 9, 0, tzinfo=UTC), False),
    )
    @patch("app.repositories.content_repository.db_connection")
    def test_reached_end_marks_comment_crawl_done_even_below_target(
        self,
        db_connection,
        _schedule_next_comment_crawl,
    ) -> None:
        connection = MagicMock()
        cursor = MagicMock()
        db_connection.return_value.__enter__.return_value = connection
        connection.cursor.return_value.__enter__.return_value = cursor
        cursor.fetchone.return_value = (
            datetime(2026, 7, 2, 12, 0, tzinfo=UTC),
            datetime(2026, 7, 2, 12, 30, tzinfo=UTC),
            300,
            0,
            "DONE",
        )

        finalize_comment_crawl(
            platform="instagram",
            content_id=12,
            collected_comments=693,
            target_comments=1200,
            status_reason="reached_end",
        )

        _, update_args = cursor.execute.call_args_list[1][0]
        self.assertEqual(update_args[0], 693)
        self.assertEqual(update_args[1], "DONE")
        self.assertEqual(update_args[2], "reached_end")
        self.assertEqual(update_args[3], 0)
        self.assertIsNone(update_args[5])
        self.assertEqual(update_args[6], True)
        connection.commit.assert_called()

    @patch(
        "app.repositories.content_repository._schedule_next_comment_crawl",
        return_value=(datetime(2026, 7, 3, 9, 0, tzinfo=UTC), False),
    )
    @patch("app.repositories.content_repository.db_connection")
    def test_reached_end_uses_tolerance_reason_for_large_targets(
        self,
        db_connection,
        _schedule_next_comment_crawl,
    ) -> None:
        connection = MagicMock()
        cursor = MagicMock()
        db_connection.return_value.__enter__.return_value = connection
        connection.cursor.return_value.__enter__.return_value = cursor
        cursor.fetchone.return_value = (
            datetime(2026, 7, 2, 12, 0, tzinfo=UTC),
            datetime(2026, 7, 2, 12, 30, tzinfo=UTC),
            300,
            0,
            "DONE",
        )

        finalize_comment_crawl(
            platform="instagram",
            content_id=12,
            collected_comments=693,
            target_comments=989,
            status_reason="reached_end",
        )

        _, update_args = cursor.execute.call_args_list[1][0]
        self.assertEqual(update_args[1], "DONE")
        self.assertEqual(update_args[2], "target_tolerance_reached_end")
        self.assertIsNone(update_args[5])
        self.assertEqual(update_args[6], True)


class CommentPersistenceTests(unittest.TestCase):
    @patch("app.repositories.content_repository.require_social_platform")
    @patch("app.repositories.content_repository.db_connection")
    def test_upsert_comments_links_social_user(self, db_connection, require_social_platform) -> None:
        connection = MagicMock()
        cursor = MagicMock()
        db_connection.return_value.__enter__.return_value = connection
        connection.cursor.return_value.__enter__.return_value = cursor
        require_social_platform.return_value = MagicMock(platform_code="IG")
        cursor.fetchone.side_effect = [
            (501,),
            (1,),
        ]

        metrics = upsert_comments(
            platform="instagram",
            content_id=12,
            rows=[
                {
                    "username": "alice",
                    "username_picture_url": "https://cdn.example.com/alice.jpg",
                    "comment_text": "halo",
                    "comment_external_id": "comment-1",
                }
            ],
            label_map={},
        )

        self.assertEqual(metrics["processed"], 1)
        self.assertEqual(metrics["collected_comments"], 1)
        self.assertEqual(metrics["failed"], 0)
        social_user_sql, social_user_args = cursor.execute.call_args_list[0][0]
        self.assertIn("insert into social_user", social_user_sql.lower())
        self.assertEqual(social_user_args[0], "instagram")
        self.assertEqual(social_user_args[1], "alice")

        comment_sql, comment_args = cursor.execute.call_args_list[1][0]
        self.assertIn("insert into social_comments", comment_sql.lower())
        self.assertEqual(comment_args[2], 501)
        self.assertEqual(comment_args[3], "IG-comment-1")
        self.assertEqual(comment_args[5], "alice")
        self.assertEqual(comment_args[6], "https://cdn.example.com/alice.jpg")
        connection.commit.assert_called_once()

    @patch("app.repositories.content_repository.require_social_platform")
    @patch("app.repositories.content_repository.db_connection")
    def test_upsert_comments_skips_empty_comment_text(self, db_connection, require_social_platform) -> None:
        connection = MagicMock()
        cursor = MagicMock()
        db_connection.return_value.__enter__.return_value = connection
        connection.cursor.return_value.__enter__.return_value = cursor
        require_social_platform.return_value = MagicMock(platform_code="IG")
        cursor.fetchone.return_value = (0,)

        metrics = upsert_comments(
            platform="instagram",
            content_id=12,
            rows=[
                {
                    "username": "alice",
                    "comment_text": "   ",
                    "comment_external_id": "comment-1",
                },
                {
                    "username": "bob",
                    "comment_text": None,
                    "comment_external_id": "comment-2",
                },
            ],
            label_map={},
        )

        self.assertEqual(metrics["processed"], 0)
        self.assertEqual(metrics["collected_comments"], 0)
        self.assertEqual(metrics["failed"], 0)
        executed_sql = "\n".join(call_args[0][0].lower() for call_args in cursor.execute.call_args_list)
        self.assertNotIn("insert into social_user", executed_sql)
        self.assertNotIn("insert into social_comments", executed_sql)
        connection.commit.assert_called_once()


class PostDetailPersistenceTests(unittest.TestCase):
    @patch("app.repositories.content_repository.require_social_platform")
    @patch("app.repositories.content_repository.db_connection")
    def test_upsert_post_details_persists_clean_caption(self, db_connection, require_social_platform) -> None:
        connection = MagicMock()
        cursor = MagicMock()
        db_connection.return_value.__enter__.return_value = connection
        connection.cursor.return_value.__enter__.return_value = cursor
        require_social_platform.return_value = MagicMock(platform_code="IG")
        cursor.fetchone.return_value = None

        metrics = upsert_post_details(
            platform="instagram",
            target_account_id=77,
            row={
                "post_url": "https://www.instagram.com/p/abc123/",
                "content_type": "reel",
                "username": "alice",
                "caption": "Halo dunia @alice #tag https://example.com\n\nLink di bio",
                "likes": "10",
                "comments": "0",
                "reposts": "1",
                "posted_at": "2026-07-20 10:00:00",
                "hashtags": "#tag",
            },
        )

        self.assertEqual(metrics["processed"], 1)
        self.assertEqual(metrics["succeeded"], 1)
        insert_sql, insert_args = cursor.execute.call_args_list[2][0]
        self.assertIn("caption_clean", insert_sql)
        self.assertEqual(insert_args[2], "IG-abc123")
        self.assertEqual(insert_args[7], "Halo dunia @alice #tag https://example.com\n\nLink di bio")
        self.assertEqual(insert_args[8], "Halo dunia alice")
        connection.commit.assert_called_once()


class LabLockTests(unittest.TestCase):
    def test_lab_is_locked_when_active_jobs_exist(self) -> None:
        with patch("app.features.lab.service.job_store.has_active_jobs", return_value=True):
            with self.assertRaises(LabConflictError) as context:
                ensure_lab_unlocked("instagram")

        self.assertEqual(str(context.exception), ACTIVE_JOB_CONFLICT_DETAIL)

    @patch("app.repositories.job_repository.settings.content_crawl_job_stale_after_hours", 6)
    @patch("app.repositories.job_repository.db_connection")
    def test_active_job_check_marks_stale_jobs_failed_first(self, db_connection) -> None:
        connection = MagicMock()
        cursor = MagicMock()
        cursor.rowcount = 1
        cursor.fetchone.return_value = None
        db_connection.return_value.__enter__.return_value = connection
        connection.cursor.return_value.__enter__.return_value = cursor

        has_active_jobs = DatabaseJobStore().has_active_jobs("instagram")

        self.assertFalse(has_active_jobs)
        cleanup_sql, cleanup_args = cursor.execute.call_args_list[0].args
        active_sql, active_args = cursor.execute.call_args_list[1].args
        self.assertIn("update content_crawl_jobs", cleanup_sql)
        self.assertIn("status in ('queued', 'running')", cleanup_sql)
        self.assertIn("coalesce(started_at, created_at)", cleanup_sql)
        self.assertEqual(cleanup_args[1], 6)
        self.assertEqual(cleanup_args[2:], ("instagram", "instagram"))
        self.assertIn("from content_crawl_jobs", active_sql)
        self.assertEqual(active_args, ("instagram", ["queued", "running"]))
        connection.commit.assert_called_once()

    @patch("app.repositories.pipeline_repository.settings.content_crawl_job_stale_after_hours", 6)
    @patch("app.repositories.pipeline_repository.db_connection")
    def test_active_pipeline_target_check_marks_stale_runs_failed_first(self, db_connection) -> None:
        connection = MagicMock()
        cursor = MagicMock()
        cursor.rowcount = 1
        cursor.fetchall.return_value = []
        db_connection.return_value.__enter__.return_value = connection
        connection.cursor.return_value.__enter__.return_value = cursor

        active_ids = DatabasePipelineStore().list_active_target_execution_ids(
            "instagram",
            job_type="full_pipeline",
            target_account_ids=[101, 102],
        )

        self.assertEqual(active_ids, [])
        cleanup_sql, cleanup_args = cursor.execute.call_args_list[0].args
        active_sql, active_args = cursor.execute.call_args_list[1].args
        self.assertIn("update pipeline_runs", cleanup_sql)
        self.assertIn("status in ('queued', 'pending', 'running')", cleanup_sql)
        self.assertIn("coalesce(started_at, created_at)", cleanup_sql)
        self.assertEqual(cleanup_args[1], 6)
        self.assertEqual(cleanup_args[2:6], ("instagram", "instagram", "full_pipeline", "full_pipeline"))
        self.assertEqual(cleanup_args[6:], ([101, 102], [101, 102]))
        self.assertIn("from pipeline_runs", active_sql)
        self.assertEqual(active_args, ("instagram", "full_pipeline", "full_pipeline", [101, 102]))
        connection.commit.assert_called_once()


class PipelineCycleTests(unittest.TestCase):
    @patch("app.repositories.pipeline_repository.db_connection")
    def test_cycle_with_running_target_does_not_create_content_enrichment_job(self, db_connection) -> None:
        connection = MagicMock()
        cursor = MagicMock()
        db_connection.return_value.__enter__.return_value = connection
        connection.cursor.return_value.__enter__.return_value = cursor
        cursor.fetchone.return_value = None
        cycle_id = uuid4()

        summary = DatabasePipelineStore().create_cycle_content_enrichment_execution(
            cycle_id=cycle_id,
            platform="instagram",
        )

        query, params = cursor.execute.call_args.args
        self.assertIn("status in ('queued', 'pending', 'running')", query.lower())
        self.assertIn("cycle_state.active_count = 0", query)
        self.assertEqual(params[0:2], (cycle_id, "instagram"))
        self.assertIsNone(summary)
        self.assertEqual(connection.commit.call_count, 2)

    @patch("app.repositories.pipeline_repository.db_connection")
    def test_cycle_terminal_targets_create_one_global_content_enrichment_job(self, db_connection) -> None:
        connection = MagicMock()
        cursor = MagicMock()
        db_connection.return_value.__enter__.return_value = connection
        connection.cursor.return_value.__enter__.return_value = cursor
        cycle_id = uuid4()
        job_id = uuid4()
        cursor.fetchone.return_value = (
            job_id,
            cycle_id,
            "instagram",
            "manual_once",
            "content_enrichment",
            None,
            "Global Content Enrichment",
            "queued",
            None,
            datetime.now(UTC),
            None,
            {},
            None,
            None,
            None,
            None,
            0,
            0,
        )

        summary = DatabasePipelineStore().create_cycle_content_enrichment_execution(
            cycle_id=cycle_id,
            platform="instagram",
        )

        query, _params = cursor.execute.call_args.args
        self.assertIn("count(*) filter (where job_type = 'full_pipeline')", query.lower())
        self.assertIn("'content_enrichment'", query.lower())
        self.assertNotIn("status = 'succeeded'", query.lower())
        self.assertIn("target_account, status", query.lower())
        self.assertIsNotNone(summary)
        self.assertEqual(summary.job_id, job_id)
        self.assertEqual(summary.cycle_id, cycle_id)
        self.assertEqual(summary.job_type, "content_enrichment")
        self.assertIsNone(summary.target_account_id)

    @patch("app.repositories.pipeline_repository.db_connection")
    def test_cycle_content_enrichment_insert_is_race_safe(self, db_connection) -> None:
        connection = MagicMock()
        cursor = MagicMock()
        db_connection.return_value.__enter__.return_value = connection
        connection.cursor.return_value.__enter__.return_value = cursor
        cursor.fetchone.return_value = None

        DatabasePipelineStore().create_cycle_content_enrichment_execution(
            cycle_id=uuid4(),
            platform="instagram",
        )

        query, _params = cursor.execute.call_args.args
        self.assertIn("on conflict do nothing", query.lower())

    @patch("app.repositories.pipeline_repository.db_connection")
    def test_cycle_requires_successful_content_enrichment_before_issue_detection_job(self, db_connection) -> None:
        connection = MagicMock()
        cursor = MagicMock()
        db_connection.return_value.__enter__.return_value = connection
        connection.cursor.return_value.__enter__.return_value = cursor
        cursor.fetchone.return_value = None
        cycle_id = uuid4()

        summary = DatabasePipelineStore().create_cycle_issue_detection_execution(
            cycle_id=cycle_id,
            platform="instagram",
        )

        query, params = cursor.execute.call_args.args
        self.assertIn("job_type = 'content_enrichment'", query.lower())
        self.assertIn("status = 'succeeded'", query.lower())
        self.assertIn("cycle_state.content_enrichment_succeeded_count > 0", query)
        self.assertEqual(params[0:2], (cycle_id, "instagram"))
        self.assertIsNone(summary)
        self.assertEqual(connection.commit.call_count, 3)

    @patch("app.repositories.pipeline_repository.db_connection")
    def test_cycle_terminal_targets_create_one_global_issue_detection_job(self, db_connection) -> None:
        connection = MagicMock()
        cursor = MagicMock()
        db_connection.return_value.__enter__.return_value = connection
        connection.cursor.return_value.__enter__.return_value = cursor
        cycle_id = uuid4()
        job_id = uuid4()
        cursor.fetchone.return_value = (
            job_id,
            cycle_id,
            "instagram",
            "manual_once",
            "issue_detection",
            None,
            "Global Issue Detection",
            "queued",
            None,
            datetime.now(UTC),
            None,
            {},
            None,
            None,
            None,
            None,
            0,
            0,
        )

        summary = DatabasePipelineStore().create_cycle_issue_detection_execution(
            cycle_id=cycle_id,
            platform="instagram",
        )

        query, _params = cursor.execute.call_args.args
        self.assertIn("'issue_detection'", query.lower())
        self.assertIn("content_enrichment_succeeded_count", query)
        self.assertIn("on conflict do nothing", query.lower())
        self.assertIsNotNone(summary)
        self.assertEqual(summary.job_id, job_id)
        self.assertEqual(summary.cycle_id, cycle_id)
        self.assertEqual(summary.job_type, "issue_detection")
        self.assertIsNone(summary.target_account_id)

    @patch("app.tasks.content_enrichment.enqueue_pipeline_content_enrichment")
    @patch("app.services.pipeline.execution.pipeline_store")
    def test_try_finalize_pipeline_cycle_enqueues_job4_once(self, pipeline_store_mock, enqueue) -> None:
        cycle_id = uuid4()
        job_id = uuid4()
        pipeline_store_mock.create_cycle_content_enrichment_execution.return_value = PipelineExecutionSummary(
            job_id=job_id,
            cycle_id=cycle_id,
            execution_type="manual_once",
            job_type="content_enrichment",
            target_account_id=None,
            target_account="Global Content Enrichment",
            status="queued",
        )

        summary = try_finalize_pipeline_cycle(cycle_id, "instagram")

        self.assertEqual(summary.job_id, job_id)
        enqueue.assert_called_once_with(
            platform="instagram",
            cycle_id=str(cycle_id),
            job_id=str(job_id),
        )

    @patch("app.tasks.issue_detection.enqueue_pipeline_issue_detection")
    @patch("app.services.pipeline.execution.pipeline_store")
    def test_try_finalize_issue_detection_cycle_enqueues_job5_once(self, pipeline_store_mock, enqueue) -> None:
        cycle_id = uuid4()
        job_id = uuid4()
        pipeline_store_mock.create_cycle_issue_detection_execution.return_value = PipelineExecutionSummary(
            job_id=job_id,
            cycle_id=cycle_id,
            execution_type="manual_once",
            job_type="issue_detection",
            target_account_id=None,
            target_account="Global Issue Detection",
            status="queued",
        )

        summary = try_finalize_issue_detection_cycle(cycle_id, "instagram")

        self.assertEqual(summary.job_id, job_id)
        enqueue.assert_called_once_with(
            platform="instagram",
            cycle_id=str(cycle_id),
            job_id=str(job_id),
        )


class WorkerClientTests(unittest.TestCase):
    def test_timeout_is_mapped_to_worker_client_error(self) -> None:
        with patch("app.clients.worker_client.get_worker_url", return_value="http://worker"), patch(
            "app.clients.worker_client.request.urlopen",
            side_effect=TimeoutError("timed out"),
        ):
            with self.assertRaisesRegex(WorkerClientError, "Worker request timed out after"):
                _request_json("instagram", "POST", "/jobs/execute", {})


if __name__ == "__main__":
    unittest.main()
