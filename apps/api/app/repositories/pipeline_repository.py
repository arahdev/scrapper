import json
from datetime import UTC, datetime, timedelta
from uuid import UUID

from app.db import db_connection
from app.features.pipeline.schemas import PipelineActionRequest, PipelineExecutionSummary, PipelineStatusResponse
from app.features.shared.platforms import PlatformName


def _default_status() -> PipelineStatusResponse:
    return PipelineStatusResponse(
        mode="stopped",
        interval_label="every 3 hours",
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

    def _upsert_status(self, platform: PlatformName, status: PipelineStatusResponse) -> PipelineStatusResponse:
        timestamp = datetime.now(UTC)
        with db_connection() as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    """
                    insert into social_pipeline_statuses (
                        platform, mode, started_at, last_scheduled_run_at, next_scheduled_run_at,
                        interval_label, message, created_at, updated_at
                    ) values (%s, %s, %s, %s, %s, %s, %s, %s, %s)
                    on conflict (platform) do update
                    set mode = excluded.mode,
                        started_at = excluded.started_at,
                        last_scheduled_run_at = excluded.last_scheduled_run_at,
                        next_scheduled_run_at = excluded.next_scheduled_run_at,
                        interval_label = excluded.interval_label,
                        message = excluded.message,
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
                "mode": "manual",
                "message": message or current.message,
            }
        )
        return self._upsert_status(platform, next_status)

    def start_auto(self, platform: PlatformName, message: str | None = None) -> PipelineStatusResponse:
        now = datetime.now(UTC)
        status = PipelineStatusResponse(
            mode="auto_running",
            started_at=now,
            last_scheduled_run_at=None,
            next_scheduled_run_at=now + timedelta(hours=3),
            interval_label="every 3 hours",
            message=message or "Auto Pipeline aktif.",
        )
        return self._upsert_status(platform, status)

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
                        job_id, platform, execution_type, job_type, target_account, status,
                        started_at, finished_at, stage_progress_json, duration, error_message,
                        found, new_count, processed, failed, retry_kind, retry_payload_json,
                        created_at, updated_at
                    ) values (
                        %s, %s, %s, %s, %s, %s, %s, %s, %s::jsonb, %s, %s,
                        %s, %s, %s, %s, %s, %s::jsonb, %s, %s
                    )
                    on conflict (job_id) do update
                    set execution_type = excluded.execution_type,
                        job_type = excluded.job_type,
                        target_account = excluded.target_account,
                        status = excluded.status,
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
                        execution.target_account,
                        execution.status,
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
                    select job_id, platform, execution_type, job_type, target_account, status,
                           started_at, finished_at, stage_progress_json, duration, error_message,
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
                    target_account=row[4],
                    status=str(row[5]),
                    started_at=row[6],
                    finished_at=row[7],
                    stage_progress=row[8] if isinstance(row[8], dict) else None,
                    duration=row[9],
                    error_message=row[10],
                    found=row[11],
                    new=row[12],
                    processed=row[13],
                    failed=row[14],
                )
            )
        return items

    def get_execution(self, platform: PlatformName, job_id: UUID) -> PipelineExecutionSummary | None:
        with db_connection() as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    """
                    select job_id, platform, execution_type, job_type, target_account, status,
                           started_at, finished_at, stage_progress_json, duration, error_message,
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
            target_account=row[4],
            status=str(row[5]),
            started_at=row[6],
            finished_at=row[7],
            stage_progress=row[8] if isinstance(row[8], dict) else None,
            duration=row[9],
            error_message=row[10],
            found=row[11],
            new=row[12],
            processed=row[13],
            failed=row[14],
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
