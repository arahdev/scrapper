import json
from datetime import UTC, datetime, timedelta
from uuid import UUID

from app.db import db_connection
from app.config import settings
from app.features.pipeline.schemas import PipelineActionRequest, PipelineExecutionSummary, PipelineStatusResponse
from app.features.shared.platforms import PlatformName


def _default_status() -> PipelineStatusResponse:
    return PipelineStatusResponse(
        mode="stopped",
        interval_label=f"every {settings.pipeline_auto_interval_hours} hours",
        message="Auto Pipeline belum dijalankan.",
    )


def _row_to_status(row: tuple[object, ...] | None) -> PipelineStatusResponse:
    if row is None:
        return _default_status()
    return PipelineStatusResponse(
        mode=str(row[0]),
        started_at=row[1],
        last_scheduled_run_at=row[2],
        next_scheduled_run_at=row[3],
        interval_label=row[4],
        message=row[5],
    )
class DatabasePipelineStore:
    @property
    def _auto_interval(self) -> timedelta:
        return timedelta(hours=settings.pipeline_auto_interval_hours)

    @property
    def _auto_interval_label(self) -> str:
        hours = settings.pipeline_auto_interval_hours
        return f"every {hours} hour" if hours == 1 else f"every {hours} hours"

    def get_status(self, platform: PlatformName) -> PipelineStatusResponse:
        with db_connection() as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    """
                    select mode, started_at, last_scheduled_run_at, next_scheduled_run_at,
                           interval_label, message
                    from social_pipeline_statuses
                    where platform = %s
                    """,
                    (platform,),
                )
                row = cursor.fetchone()
        return _row_to_status(row)

    def _upsert_status(
        self,
        platform: PlatformName,
        status: PipelineStatusResponse,
        *,
        auto_payload: PipelineActionRequest | None = None,
    ) -> PipelineStatusResponse:
        timestamp = datetime.now(UTC)
        with db_connection() as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    """
                    insert into social_pipeline_statuses (
                        platform, mode, started_at, last_scheduled_run_at, next_scheduled_run_at,
                        interval_label, message, auto_payload_json, created_at, updated_at
                    ) values (%s, %s, %s, %s, %s, %s, %s, %s::jsonb, %s, %s)
                    on conflict (platform) do update
                    set mode = excluded.mode,
                        started_at = excluded.started_at,
                        last_scheduled_run_at = excluded.last_scheduled_run_at,
                        next_scheduled_run_at = excluded.next_scheduled_run_at,
                        interval_label = excluded.interval_label,
                        message = excluded.message,
                        auto_payload_json = coalesce(excluded.auto_payload_json, social_pipeline_statuses.auto_payload_json),
                        updated_at = excluded.updated_at
                    returning mode, started_at, last_scheduled_run_at, next_scheduled_run_at,
                              interval_label, message
                    """,
                    (
                        platform,
                        status.mode,
                        status.started_at,
                        status.last_scheduled_run_at,
                        status.next_scheduled_run_at,
                        status.interval_label,
                        status.message,
                        json.dumps(auto_payload.model_dump(mode="json")) if auto_payload is not None else None,
                        timestamp,
                        timestamp,
                    ),
                )
                row = cursor.fetchone()
            connection.commit()
        return _row_to_status(row)

    def mark_manual_activity(self, platform: PlatformName, message: str | None = None) -> PipelineStatusResponse:
        current = self.get_status(platform)
        next_status = current.model_copy(
            update={
                "mode": "auto_running" if current.mode == "auto_running" else "manual",
                "interval_label": self._auto_interval_label if current.mode == "auto_running" else current.interval_label,
                "message": message or current.message,
            }
        )
        return self._upsert_status(platform, next_status)

    def start_auto(
        self,
        platform: PlatformName,
        auto_payload: PipelineActionRequest,
        message: str | None = None,
    ) -> PipelineStatusResponse:
        now = datetime.now(UTC)
        status = PipelineStatusResponse(
            mode="auto_running",
            started_at=now,
            last_scheduled_run_at=None,
            next_scheduled_run_at=now + self._auto_interval,
            interval_label=self._auto_interval_label,
            message=message or "Auto Pipeline aktif.",
        )
        return self._upsert_status(platform, status, auto_payload=auto_payload)

    def stop_auto(self, platform: PlatformName, message: str | None = None) -> PipelineStatusResponse:
        current = self.get_status(platform)
        status = current.model_copy(
            update={
                "mode": "stopped",
                "next_scheduled_run_at": None,
                "message": message or "Auto Pipeline dihentikan.",
            }
        )
        return self._upsert_status(platform, status)

    def mark_error(self, platform: PlatformName, message: str) -> PipelineStatusResponse:
        current = self.get_status(platform)
        status = current.model_copy(update={"mode": "error", "message": message})
        return self._upsert_status(platform, status)

    def claim_due_auto_run(
        self,
        platform: PlatformName,
    ) -> tuple[PipelineStatusResponse, PipelineActionRequest] | None:
        now = datetime.now(UTC)
        next_run_at = now + self._auto_interval
        with db_connection() as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    """
                    update social_pipeline_statuses
                    set last_scheduled_run_at = %s,
                        next_scheduled_run_at = %s,
                        interval_label = %s,
                        message = %s,
                        updated_at = %s
                    where platform = %s
                      and mode = 'auto_running'
                      and next_scheduled_run_at is not null
                      and next_scheduled_run_at <= %s
                      and auto_payload_json is not null
                    returning mode, started_at, last_scheduled_run_at, next_scheduled_run_at,
                              interval_label, message, auto_payload_json
                    """,
                    (
                        now,
                        next_run_at,
                        self._auto_interval_label,
                        f"Scheduled run dimulai pada {now.isoformat()}",
                        now,
                        platform,
                        now,
                    ),
                )
                row = cursor.fetchone()
            connection.commit()
        if row is None:
            return None
        payload = row[6] if isinstance(row[6], dict) else json.loads(row[6])
        return _row_to_status(row[:6]), PipelineActionRequest.model_validate(payload)

    def finish_auto_run(
        self,
        platform: PlatformName,
        *,
        message: str,
    ) -> PipelineStatusResponse:
        current = self.get_status(platform)
        if current.mode != "auto_running":
            return current
        status = current.model_copy(
            update={
                "mode": "auto_running",
                "interval_label": self._auto_interval_label,
                "message": message,
            }
        )
        return self._upsert_status(platform, status)

    def record_execution(
        self,
        platform: PlatformName,
        execution: PipelineExecutionSummary,
        *,
        retry_kind: str,
        retry_payload: PipelineActionRequest,
    ) -> PipelineExecutionSummary:
        timestamp = datetime.now(UTC)
        with db_connection() as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    """
                    insert into social_pipeline_executions (
                        job_id, platform, execution_type, job_type, target_account_id, target_account, status,
                        assigned_worker, started_at, finished_at, stage_progress_json, duration, error_message,
                        found, new_count, processed, failed, retry_kind, retry_payload_json,
                        created_at, updated_at
                    ) values (
                        %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s::jsonb, %s, %s,
                        %s, %s, %s, %s, %s, %s::jsonb, %s, %s
                    )
                    on conflict (job_id) do update
                    set execution_type = excluded.execution_type,
                        job_type = excluded.job_type,
                        target_account_id = excluded.target_account_id,
                        target_account = excluded.target_account,
                        status = excluded.status,
                        assigned_worker = excluded.assigned_worker,
                        started_at = excluded.started_at,
                        finished_at = excluded.finished_at,
                        stage_progress_json = excluded.stage_progress_json,
                        duration = excluded.duration,
                        error_message = excluded.error_message,
                        found = excluded.found,
                        new_count = excluded.new_count,
                        processed = excluded.processed,
                        failed = excluded.failed,
                        retry_kind = excluded.retry_kind,
                        retry_payload_json = excluded.retry_payload_json,
                        updated_at = excluded.updated_at
                    """,
                    (
                        execution.job_id,
                        platform,
                        execution.execution_type,
                        execution.job_type,
                        execution.target_account_id,
                        execution.target_account,
                        execution.status,
                        execution.assigned_worker,
                        execution.started_at,
                        execution.finished_at,
                        json.dumps(
                            execution.stage_progress.model_dump(mode="json")
                            if execution.stage_progress is not None
                            else None
                        ),
                        execution.duration,
                        execution.error_message,
                        execution.found,
                        execution.new,
                        execution.processed,
                        execution.failed,
                        retry_kind,
                        json.dumps(retry_payload.model_dump(mode="json")),
                        timestamp,
                        timestamp,
                    ),
                )
            connection.commit()
        return execution

    def list_executions(self, platform: PlatformName) -> list[PipelineExecutionSummary]:
        with db_connection() as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    """
                    select job_id, platform, execution_type, job_type, target_account_id, target_account, status,
                           assigned_worker, started_at, finished_at, stage_progress_json, duration, error_message,
                           found, new_count, processed, failed
                    from social_pipeline_executions
                    where platform = %s
                    order by coalesce(started_at, created_at) desc, created_at desc
                    limit 100
                    """,
                    (platform,),
                )
                rows = cursor.fetchall()
        items: list[PipelineExecutionSummary] = []
        for row in rows:
            items.append(
                PipelineExecutionSummary(
                    job_id=row[0],
                    execution_type=str(row[2]),
                    job_type=str(row[3]),
                    target_account_id=row[4],
                    target_account=row[5],
                    status=str(row[6]),
                    assigned_worker=row[7],
                    started_at=row[8],
                    finished_at=row[9],
                    stage_progress=row[10] if isinstance(row[10], dict) else None,
                    duration=row[11],
                    error_message=row[12],
                    found=row[13],
                    new=row[14],
                    processed=row[15],
                    failed=row[16],
                )
            )
        return items

    def get_execution(self, platform: PlatformName, job_id: UUID) -> PipelineExecutionSummary | None:
        with db_connection() as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    """
                    select job_id, platform, execution_type, job_type, target_account_id, target_account, status,
                           assigned_worker, started_at, finished_at, stage_progress_json, duration, error_message,
                           found, new_count, processed, failed
                    from social_pipeline_executions
                    where platform = %s and job_id = %s
                    limit 1
                    """,
                    (platform, job_id),
                )
                row = cursor.fetchone()
        if row is None:
            return None
        return PipelineExecutionSummary(
                job_id=row[0],
                execution_type=str(row[2]),
                job_type=str(row[3]),
                target_account_id=row[4],
                target_account=row[5],
                status=str(row[6]),
                assigned_worker=row[7],
                started_at=row[8],
                finished_at=row[9],
                stage_progress=row[10] if isinstance(row[10], dict) else None,
                duration=row[11],
                error_message=row[12],
                found=row[13],
                new=row[14],
                processed=row[15],
                failed=row[16],
            )

    def latest_execution(self, platform: PlatformName) -> PipelineExecutionSummary | None:
        items = self.list_executions(platform)
        return items[0] if items else None

    def has_running_execution(self, platform: PlatformName, *, job_type: str | None = None) -> bool:
        with db_connection() as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    """
                    select 1
                    from social_pipeline_executions
                    where platform = %s
                      and status in ('running', 'queued', 'pending')
                      and (%s::text is null or job_type = %s)
                    limit 1
                    """,
                    (platform, job_type, job_type),
                )
                row = cursor.fetchone()
        return row is not None

    def list_active_target_execution_ids(
        self,
        platform: PlatformName,
        *,
        job_type: str | None = None,
        target_account_ids: list[int],
    ) -> list[int]:
        if not target_account_ids:
            return []
        with db_connection() as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    """
                    select distinct target_account_id
                    from social_pipeline_executions
                    where platform = %s
                      and status in ('running', 'queued', 'pending')
                      and (%s::text is null or job_type = %s)
                      and target_account_id = any(%s::bigint[])
                    """,
                    (platform, job_type, job_type, target_account_ids),
                )
                rows = cursor.fetchall()
        return [int(row[0]) for row in rows if row[0] is not None]

    def get_retry_request(self, job_id: UUID) -> tuple[str, PipelineActionRequest] | None:
        with db_connection() as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    """
                    select retry_kind, retry_payload_json
                    from social_pipeline_executions
                    where job_id = %s
                    """,
                    (job_id,),
                )
                row = cursor.fetchone()
        if row is None or row[0] is None or row[1] is None:
            return None
        payload = row[1] if isinstance(row[1], dict) else json.loads(row[1])
        return str(row[0]), PipelineActionRequest.model_validate(payload)


pipeline_store = DatabasePipelineStore()
