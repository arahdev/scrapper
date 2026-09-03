import json
from datetime import UTC, datetime, time, timedelta
from typing import Literal, cast
from uuid import UUID, uuid4

from app.db import db_connection
from app.config import settings
from app.features.pipeline.schemas import (
    PipelineActionRequest,
    PipelineCycleSummary,
    PipelineExecutionSummary,
    PipelineStageProgress,
    PipelineStatusResponse,
)
from app.features.shared.platforms import PlatformName
from app.services.pipeline.schedule import (
    fixed_time_schedule_label,
    next_fixed_time_run_at,
    normalize_fixed_execution_times,
    parse_fixed_execution_times,
)

ScheduleMode = Literal["interval", "fixed_time"]


def _format_duration(started_at: datetime, finished_at: datetime) -> str:
    total_seconds = max(0, int((finished_at - started_at).total_seconds()))
    minutes, seconds = divmod(total_seconds, 60)
    hours, minutes = divmod(minutes, 60)
    if hours > 0:
        return f"{hours}j {minutes}m"
    if minutes > 0:
        return f"{minutes}m {seconds}d"
    return f"{seconds}d"


def _interval_schedule_label(interval_hours: int | None = None) -> str:
    hours = interval_hours or settings.pipeline_auto_interval_hours
    return f"every {hours} hour" if hours == 1 else f"every {hours} hours"


def _default_schedule_mode() -> ScheduleMode:
    return settings.schedule_mode


def _default_fixed_execution_times() -> tuple[time, ...]:
    if settings.schedule_mode != "fixed_time":
        return ()
    return parse_fixed_execution_times(settings.schedule_fixed_times)


def _coerce_schedule_mode(value: object | None) -> ScheduleMode:
    if value in ("interval", "fixed_time"):
        return cast(ScheduleMode, value)
    return _default_schedule_mode()


def _coerce_interval_hours(value: object | None) -> int:
    try:
        interval_hours = int(value) if value is not None else settings.pipeline_auto_interval_hours
    except (TypeError, ValueError):
        interval_hours = settings.pipeline_auto_interval_hours
    return interval_hours if interval_hours >= 1 else settings.pipeline_auto_interval_hours


def _coerce_fixed_execution_times(value: object | None, schedule_mode: ScheduleMode) -> tuple[time, ...]:
    if schedule_mode != "fixed_time":
        return ()
    if isinstance(value, list):
        return normalize_fixed_execution_times([str(item) for item in value])
    if isinstance(value, tuple):
        return normalize_fixed_execution_times([str(item) for item in value])
    if isinstance(value, str) and value.strip():
        return parse_fixed_execution_times(value)
    return _default_fixed_execution_times()


def _schedule_label(
    schedule_mode: ScheduleMode | None = None,
    interval_hours: int | None = None,
    fixed_execution_times: tuple[time, ...] | None = None,
) -> str:
    resolved_mode = schedule_mode or _default_schedule_mode()
    if resolved_mode == "fixed_time":
        return fixed_time_schedule_label(
            fixed_execution_times or _default_fixed_execution_times(),
            settings.celery_timezone,
        )
    return _interval_schedule_label(interval_hours)


def _default_status() -> PipelineStatusResponse:
    schedule_mode = _default_schedule_mode()
    fixed_execution_times = _default_fixed_execution_times()
    interval_hours = settings.pipeline_auto_interval_hours
    return PipelineStatusResponse(
        mode="stopped",
        interval_label=_schedule_label(schedule_mode, interval_hours, fixed_execution_times),
        schedule_mode=schedule_mode,
        schedule_interval_hours=interval_hours,
        schedule_fixed_times=[item.strftime("%H:%M") for item in fixed_execution_times],
        schedule_timezone=settings.celery_timezone,
        message="Auto Pipeline belum dijalankan.",
    )


def _row_to_status(row: tuple[object, ...] | None) -> PipelineStatusResponse:
    if row is None:
        return _default_status()
    schedule_mode = _coerce_schedule_mode(row[6] if len(row) > 6 else None)
    interval_hours = _coerce_interval_hours(row[7] if len(row) > 7 else None)
    fixed_execution_times = _coerce_fixed_execution_times(row[8] if len(row) > 8 else None, schedule_mode)
    return PipelineStatusResponse(
        mode=str(row[0]),
        started_at=row[1],
        last_scheduled_run_at=row[2],
        next_scheduled_run_at=row[3],
        interval_label=row[4] or _schedule_label(schedule_mode, interval_hours, fixed_execution_times),
        schedule_mode=schedule_mode,
        schedule_interval_hours=interval_hours,
        schedule_fixed_times=[item.strftime("%H:%M") for item in fixed_execution_times],
        schedule_timezone=settings.celery_timezone,
        message=row[5],
    )


class DatabasePipelineStore:
    @property
    def _auto_interval(self) -> timedelta:
        return timedelta(hours=settings.pipeline_auto_interval_hours)

    @property
    def _auto_interval_label(self) -> str:
        return _interval_schedule_label()

    @property
    def _fixed_execution_times(self) -> tuple[time, ...]:
        return _default_fixed_execution_times()

    @property
    def _schedule_label(self) -> str:
        return _schedule_label()

    def _next_auto_run_at(
        self,
        reference: datetime,
        schedule_mode: ScheduleMode | None = None,
        interval_hours: int | None = None,
        fixed_execution_times: tuple[time, ...] | None = None,
    ) -> datetime:
        resolved_mode = schedule_mode or _default_schedule_mode()
        if resolved_mode == "fixed_time":
            return next_fixed_time_run_at(
                reference,
                fixed_execution_times or self._fixed_execution_times,
                settings.celery_timezone,
            )
        return reference + timedelta(hours=interval_hours or settings.pipeline_auto_interval_hours)

    def get_status(self, platform: PlatformName) -> PipelineStatusResponse:
        with db_connection() as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    """
                    select mode, started_at, last_scheduled_run_at, next_scheduled_run_at,
                           interval_label, message, schedule_mode, schedule_interval_hours, schedule_fixed_times
                    from pipeline_statuses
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
                    insert into pipeline_statuses (
                        platform, mode, started_at, last_scheduled_run_at, next_scheduled_run_at,
                        interval_label, schedule_mode, schedule_interval_hours, schedule_fixed_times, message,
                        auto_payload_json, created_at, updated_at
                    ) values (%s, %s, %s, %s, %s, %s, %s, %s, %s::text[], %s, %s::jsonb, %s, %s)
                    on conflict (platform) do update
                    set mode = excluded.mode,
                        started_at = excluded.started_at,
                        last_scheduled_run_at = excluded.last_scheduled_run_at,
                        next_scheduled_run_at = excluded.next_scheduled_run_at,
                        interval_label = excluded.interval_label,
                        schedule_mode = excluded.schedule_mode,
                        schedule_interval_hours = excluded.schedule_interval_hours,
                        schedule_fixed_times = excluded.schedule_fixed_times,
                        message = excluded.message,
                        auto_payload_json = coalesce(excluded.auto_payload_json, pipeline_statuses.auto_payload_json),
                        updated_at = excluded.updated_at
                    returning mode, started_at, last_scheduled_run_at, next_scheduled_run_at,
                              interval_label, message, schedule_mode, schedule_interval_hours, schedule_fixed_times
                    """,
                    (
                        platform,
                        status.mode,
                        status.started_at,
                        status.last_scheduled_run_at,
                        status.next_scheduled_run_at,
                        status.interval_label,
                        status.schedule_mode,
                        status.schedule_interval_hours,
                        status.schedule_fixed_times,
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
        keep_auto_running = current.mode == "auto_running" or current.next_scheduled_run_at is not None
        fixed_execution_times = _coerce_fixed_execution_times(
            current.schedule_fixed_times,
            current.schedule_mode,
        )
        interval_hours = _coerce_interval_hours(current.schedule_interval_hours)
        next_status = current.model_copy(
            update={
                "mode": "auto_running" if keep_auto_running else "manual",
                "interval_label": (
                    _schedule_label(current.schedule_mode, interval_hours, fixed_execution_times)
                    if keep_auto_running
                    else current.interval_label
                ),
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
        current = self.get_status(platform)
        fixed_execution_times = _coerce_fixed_execution_times(
            current.schedule_fixed_times,
            current.schedule_mode,
        )
        interval_hours = _coerce_interval_hours(current.schedule_interval_hours)
        now = datetime.now(UTC)
        status = PipelineStatusResponse(
            mode="auto_running",
            started_at=now,
            last_scheduled_run_at=None,
            next_scheduled_run_at=self._next_auto_run_at(
                now,
                current.schedule_mode,
                interval_hours,
                fixed_execution_times,
            ),
            interval_label=_schedule_label(current.schedule_mode, interval_hours, fixed_execution_times),
            schedule_mode=current.schedule_mode,
            schedule_interval_hours=interval_hours,
            schedule_fixed_times=current.schedule_fixed_times,
            schedule_timezone=settings.celery_timezone,
            message=message or "Auto Pipeline aktif.",
        )
        return self._upsert_status(platform, status, auto_payload=auto_payload)

    def update_auto_schedule(
        self,
        platform: PlatformName,
        *,
        schedule_mode: ScheduleMode,
        interval_hours: int | None,
        fixed_execution_times: tuple[time, ...],
    ) -> PipelineStatusResponse:
        current = self.get_status(platform)
        resolved_interval_hours = _coerce_interval_hours(interval_hours or current.schedule_interval_hours)
        now = datetime.now(UTC)
        next_scheduled_run_at = (
            self._next_auto_run_at(now, schedule_mode, resolved_interval_hours, fixed_execution_times)
            if current.next_scheduled_run_at is not None
            else None
        )
        status = current.model_copy(
            update={
                "next_scheduled_run_at": next_scheduled_run_at,
                "interval_label": _schedule_label(schedule_mode, resolved_interval_hours, fixed_execution_times),
                "schedule_mode": schedule_mode,
                "schedule_interval_hours": resolved_interval_hours,
                "schedule_fixed_times": [item.strftime("%H:%M") for item in fixed_execution_times],
                "schedule_timezone": settings.celery_timezone,
                "message": "Jadwal Auto Pipeline berhasil diperbarui.",
            }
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
        keep_auto_running = current.next_scheduled_run_at is not None
        fixed_execution_times = _coerce_fixed_execution_times(
            current.schedule_fixed_times,
            current.schedule_mode,
        )
        interval_hours = _coerce_interval_hours(current.schedule_interval_hours)
        status = current.model_copy(
            update={
                "mode": "auto_running" if keep_auto_running else "error",
                "interval_label": (
                    _schedule_label(current.schedule_mode, interval_hours, fixed_execution_times)
                    if keep_auto_running
                    else current.interval_label
                ),
                "message": message,
            }
        )
        return self._upsert_status(platform, status)

    def claim_due_auto_run(
        self,
        platform: PlatformName,
    ) -> tuple[PipelineStatusResponse, PipelineActionRequest] | None:
        now = datetime.now(UTC)
        with db_connection() as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    """
                    select mode, started_at, last_scheduled_run_at, next_scheduled_run_at,
                           interval_label, message, auto_payload_json, schedule_mode, schedule_interval_hours, schedule_fixed_times
                    from pipeline_statuses
                    where platform = %s
                      and mode in ('auto_running', 'error')
                      and next_scheduled_run_at is not null
                      and next_scheduled_run_at <= %s
                      and auto_payload_json is not null
                    for update
                    """,
                    (
                        platform,
                        now,
                    ),
                )
                row = cursor.fetchone()
                if row is None:
                    connection.commit()
                    return None

                schedule_mode = _coerce_schedule_mode(row[7])
                interval_hours = _coerce_interval_hours(row[8])
                fixed_execution_times = _coerce_fixed_execution_times(row[9], schedule_mode)
                next_run_at = self._next_auto_run_at(now, schedule_mode, interval_hours, fixed_execution_times)
                cursor.execute(
                    """
                    update pipeline_statuses
                    set mode = 'auto_running',
                        last_scheduled_run_at = %s,
                        next_scheduled_run_at = %s,
                        interval_label = %s,
                        schedule_mode = %s,
                        schedule_interval_hours = %s,
                        schedule_fixed_times = %s::text[],
                        message = %s,
                        updated_at = %s
                    where platform = %s
                    returning mode, started_at, last_scheduled_run_at, next_scheduled_run_at,
                              interval_label, message, schedule_mode, schedule_interval_hours, schedule_fixed_times
                    """,
                    (
                        now,
                        next_run_at,
                        _schedule_label(schedule_mode, interval_hours, fixed_execution_times),
                        schedule_mode,
                        interval_hours,
                        [item.strftime("%H:%M") for item in fixed_execution_times],
                        f"Scheduled run dimulai pada {now.isoformat()}",
                        now,
                        platform,
                    ),
                )
                status_row = cursor.fetchone()
            connection.commit()
        payload = row[6] if isinstance(row[6], dict) else json.loads(row[6])
        return _row_to_status(status_row), PipelineActionRequest.model_validate(payload)

    def finish_auto_run(
        self,
        platform: PlatformName,
        *,
        message: str,
    ) -> PipelineStatusResponse:
        current = self.get_status(platform)
        if current.mode != "auto_running":
            return current
        fixed_execution_times = _coerce_fixed_execution_times(
            current.schedule_fixed_times,
            current.schedule_mode,
        )
        interval_hours = _coerce_interval_hours(current.schedule_interval_hours)
        status = current.model_copy(
            update={
                "mode": "auto_running",
                "interval_label": _schedule_label(current.schedule_mode, interval_hours, fixed_execution_times),
                "message": message,
            }
        )
        return self._upsert_status(platform, status)

    def mark_stale_active_executions_failed(
        self,
        platform: PlatformName | None = None,
        *,
        job_type: str | None = None,
        target_account_ids: list[int] | None = None,
    ) -> int:
        stale_after_hours = settings.content_crawl_job_stale_after_hours
        error_message = (
            "Marked failed automatically: stale queued/pending/running pipeline run exceeded "
            f"{stale_after_hours} hours"
        )
        with db_connection() as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    """
                    update pipeline_runs
                    set status = 'failed',
                        finished_at = now(),
                        updated_at = now(),
                        error_message = coalesce(error_message, %s),
                        failed = greatest(coalesce(failed, 0), 1)
                    where status in ('queued', 'pending', 'running')
                      and coalesce(started_at, created_at) < now() - (%s * interval '1 hour')
                      and (%s::text is null or platform = %s)
                      and (%s::text is null or job_type = %s)
                      and (%s::bigint[] is null or target_account_id = any(%s::bigint[]))
                    """,
                    (
                        error_message,
                        stale_after_hours,
                        platform,
                        platform,
                        job_type,
                        job_type,
                        target_account_ids,
                        target_account_ids,
                    ),
                )
                updated_count = cursor.rowcount
            connection.commit()
        return updated_count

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
                    insert into pipeline_runs (
                        job_id, cycle_id, platform, execution_type, job_type, target_account_id, target_account, status,
                        assigned_worker, started_at, finished_at, stage_progress_json, duration, error_message,
                        found, new_count, processed, failed, retry_kind, retry_payload_json,
                        created_at, updated_at
                    ) values (
                        %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s::jsonb, %s, %s,
                        %s, %s, %s, %s, %s, %s::jsonb, %s, %s
                    )
                    on conflict (job_id) do update
                    set cycle_id = excluded.cycle_id,
                        execution_type = excluded.execution_type,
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
                        execution.cycle_id,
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
                    select job_id, cycle_id, platform, execution_type, job_type, target_account_id, target_account, status,
                           assigned_worker, started_at, finished_at, stage_progress_json, duration, error_message,
                           found, new_count, processed, failed
                    from pipeline_runs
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
                    cycle_id=row[1],
                    execution_type=str(row[3]),
                    job_type=str(row[4]),
                    target_account_id=row[5],
                    target_account=row[6],
                    status=str(row[7]),
                    assigned_worker=row[8],
                    started_at=row[9],
                    finished_at=row[10],
                    stage_progress=row[11] if isinstance(row[11], dict) else None,
                    duration=row[12],
                    error_message=row[13],
                    found=row[14],
                    new=row[15],
                    processed=row[16],
                    failed=row[17],
                )
            )
        return items

    def get_execution(self, platform: PlatformName, job_id: UUID) -> PipelineExecutionSummary | None:
        with db_connection() as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    """
                    select job_id, cycle_id, platform, execution_type, job_type, target_account_id, target_account, status,
                           assigned_worker, started_at, finished_at, stage_progress_json, duration, error_message,
                           found, new_count, processed, failed
                    from pipeline_runs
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
                cycle_id=row[1],
                execution_type=str(row[3]),
                job_type=str(row[4]),
                target_account_id=row[5],
                target_account=row[6],
                status=str(row[7]),
                assigned_worker=row[8],
                started_at=row[9],
                finished_at=row[10],
                stage_progress=row[11] if isinstance(row[11], dict) else None,
                duration=row[12],
                error_message=row[13],
                found=row[14],
                new=row[15],
                processed=row[16],
                failed=row[17],
            )

    def latest_execution(self, platform: PlatformName) -> PipelineExecutionSummary | None:
        items = self.list_executions(platform)
        return items[0] if items else None

    def list_cycle_summaries(self, platform: PlatformName) -> list[PipelineCycleSummary]:
        with db_connection() as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    """
                    select cycle_id,
                           min(execution_type) as execution_type,
                           min(started_at) as started_at,
                           max(finished_at) as finished_at,
                           count(*)::integer as total_executions,
                           count(*) filter (where target_account_id is not null)::integer as target_runs,
                           count(*) filter (where target_account_id is null)::integer as global_jobs,
                           coalesce(sum(found), 0)::integer as found,
                           coalesce(sum(new_count), 0)::integer as new_count,
                           coalesce(sum(processed), 0)::integer as processed,
                           coalesce(sum(failed), 0)::integer as failed,
                           bool_or(status in ('queued', 'pending', 'running')) as has_active,
                           bool_or(status = 'failed') as has_failed,
                           bool_and(status = 'succeeded') as all_succeeded,
                           max(coalesce(started_at, created_at)) as sort_at
                    from pipeline_runs
                    where platform = %s
                      and cycle_id is not null
                    group by cycle_id
                    order by sort_at desc
                    limit 20
                    """,
                    (platform,),
                )
                rows = cursor.fetchall()

        now = datetime.now(UTC)
        summaries: list[PipelineCycleSummary] = []
        for row in rows:
            has_active = bool(row[11])
            has_failed = bool(row[12])
            all_succeeded = bool(row[13])
            status = (
                "running"
                if has_active
                else "failed"
                if has_failed
                else "succeeded"
                if all_succeeded
                else "mixed"
            )
            started_at = row[2]
            finished_at = None if has_active else row[3]
            duration = None
            if started_at is not None:
                duration = _format_duration(started_at, now if has_active else finished_at or now)
            summaries.append(
                PipelineCycleSummary(
                    cycle_id=row[0],
                    execution_type=str(row[1]),
                    status=status,
                    started_at=started_at,
                    finished_at=finished_at,
                    duration=duration,
                    total_executions=int(row[4] or 0),
                    target_runs=int(row[5] or 0),
                    global_jobs=int(row[6] or 0),
                    found=int(row[7] or 0),
                    new=int(row[8] or 0),
                    processed=int(row[9] or 0),
                    failed=int(row[10] or 0),
                )
            )
        return summaries

    def has_running_execution(self, platform: PlatformName, *, job_type: str | None = None) -> bool:
        self.mark_stale_active_executions_failed(platform, job_type=job_type)
        with db_connection() as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    """
                    select 1
                    from pipeline_runs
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
        self.mark_stale_active_executions_failed(
            platform,
            job_type=job_type,
            target_account_ids=target_account_ids,
        )
        with db_connection() as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    """
                    select distinct target_account_id
                    from pipeline_runs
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
                    from pipeline_runs
                    where job_id = %s
                    """,
                    (job_id,),
                )
                row = cursor.fetchone()
        if row is None or row[0] is None or row[1] is None:
            return None
        payload = row[1] if isinstance(row[1], dict) else json.loads(row[1])
        return str(row[0]), PipelineActionRequest.model_validate(payload)

    def create_cycle_content_enrichment_execution(
        self,
        *,
        cycle_id: UUID,
        platform: PlatformName,
    ) -> PipelineExecutionSummary | None:
        self.mark_stale_active_executions_failed(platform, job_type="full_pipeline")
        timestamp = datetime.now(UTC)
        job_id = uuid4()
        with db_connection() as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    """
                    with cycle_state as (
                        select
                            count(*) filter (
                                where job_type = 'full_pipeline'
                                  and status in ('queued', 'pending', 'running')
                            ) as active_count,
                            count(*) filter (where job_type = 'full_pipeline') as full_pipeline_count,
                            case
                                when count(*) filter (
                                    where job_type = 'full_pipeline'
                                      and execution_type = 'scheduled'
                                ) > 0 then 'scheduled'
                                else 'manual_once'
                            end as execution_type
                        from pipeline_runs
                        where cycle_id = %s
                          and platform = %s
                    )
                    insert into pipeline_runs (
                        job_id, cycle_id, platform, execution_type, job_type, target_account_id,
                        target_account, status, started_at, stage_progress_json, processed, failed,
                        created_at, updated_at
                    )
                    select
                        %s, %s, %s, cycle_state.execution_type, 'content_enrichment', null,
                        'Global Content Enrichment', 'queued', %s, %s::jsonb, 0, 0,
                        %s, %s
                    from cycle_state
                    where cycle_state.active_count = 0
                      and cycle_state.full_pipeline_count > 0
                    on conflict do nothing
                    returning job_id, cycle_id, platform, execution_type, job_type, target_account_id,
                              target_account, status, assigned_worker, started_at, finished_at,
                              stage_progress_json, duration, error_message, found, new_count,
                              processed, failed
                    """,
                    (
                        cycle_id,
                        platform,
                        job_id,
                        cycle_id,
                        platform,
                        timestamp,
                        json.dumps({}),
                        timestamp,
                        timestamp,
                    ),
                )
                row = cursor.fetchone()
            connection.commit()
        if row is None:
            return None
        return PipelineExecutionSummary(
            job_id=row[0],
            cycle_id=row[1],
            execution_type=str(row[3]),
            job_type=str(row[4]),
            target_account_id=row[5],
            target_account=row[6],
            status=str(row[7]),
            assigned_worker=row[8],
            started_at=row[9],
            finished_at=row[10],
            stage_progress=row[11] if isinstance(row[11], dict) else None,
            duration=row[12],
            error_message=row[13],
            found=row[14],
            new=row[15],
            processed=row[16],
            failed=row[17],
        )

    def update_content_enrichment_execution(
        self,
        *,
        job_id: UUID,
        status: str,
        stage_progress: PipelineStageProgress,
        processed: int,
        failed: int,
        error_message: str | None = None,
        finished_at: datetime | None = None,
        duration: str | None = None,
    ) -> None:
        timestamp = datetime.now(UTC)
        with db_connection() as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    """
                    update pipeline_runs
                    set status = %s,
                        stage_progress_json = %s::jsonb,
                        processed = %s,
                        failed = %s,
                        error_message = %s,
                        finished_at = %s,
                        duration = %s,
                        updated_at = %s
                    where job_id = %s
                      and job_type = 'content_enrichment'
                    """,
                    (
                        status,
                        json.dumps(stage_progress.model_dump(mode="json")),
                        processed,
                        failed,
                        error_message,
                        finished_at,
                        duration,
                        timestamp,
                        job_id,
                    ),
                )
            connection.commit()

    def create_cycle_issue_detection_execution(
        self,
        *,
        cycle_id: UUID,
        platform: PlatformName,
    ) -> PipelineExecutionSummary | None:
        self.mark_stale_active_executions_failed(platform, job_type="full_pipeline")
        self.mark_stale_active_executions_failed(platform, job_type="content_enrichment")
        timestamp = datetime.now(UTC)
        job_id = uuid4()
        with db_connection() as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    """
                    with cycle_state as (
                        select
                            count(*) filter (
                                where job_type = 'full_pipeline'
                                  and status in ('queued', 'pending', 'running')
                            ) as active_count,
                            count(*) filter (where job_type = 'full_pipeline') as full_pipeline_count,
                            count(*) filter (
                                where job_type = 'content_enrichment'
                                  and status = 'succeeded'
                            ) as content_enrichment_succeeded_count,
                            case
                                when count(*) filter (
                                    where job_type = 'full_pipeline'
                                      and execution_type = 'scheduled'
                                ) > 0 then 'scheduled'
                                else 'manual_once'
                            end as execution_type
                        from pipeline_runs
                        where cycle_id = %s
                          and platform = %s
                    )
                    insert into pipeline_runs (
                        job_id, cycle_id, platform, execution_type, job_type, target_account_id,
                        target_account, status, started_at, stage_progress_json, processed, failed,
                        created_at, updated_at
                    )
                    select
                        %s, %s, %s, cycle_state.execution_type, 'issue_detection', null,
                        'Global Issue Detection', 'queued', %s, %s::jsonb, 0, 0,
                        %s, %s
                    from cycle_state
                    where cycle_state.active_count = 0
                      and cycle_state.full_pipeline_count > 0
                      and cycle_state.content_enrichment_succeeded_count > 0
                    on conflict do nothing
                    returning job_id, cycle_id, platform, execution_type, job_type, target_account_id,
                              target_account, status, assigned_worker, started_at, finished_at,
                              stage_progress_json, duration, error_message, found, new_count,
                              processed, failed
                    """,
                    (
                        cycle_id,
                        platform,
                        job_id,
                        cycle_id,
                        platform,
                        timestamp,
                        json.dumps({}),
                        timestamp,
                        timestamp,
                    ),
                )
                row = cursor.fetchone()
            connection.commit()
        if row is None:
            return None
        return PipelineExecutionSummary(
            job_id=row[0],
            cycle_id=row[1],
            execution_type=str(row[3]),
            job_type=str(row[4]),
            target_account_id=row[5],
            target_account=row[6],
            status=str(row[7]),
            assigned_worker=row[8],
            started_at=row[9],
            finished_at=row[10],
            stage_progress=row[11] if isinstance(row[11], dict) else None,
            duration=row[12],
            error_message=row[13],
            found=row[14],
            new=row[15],
            processed=row[16],
            failed=row[17],
        )

    def update_issue_detection_execution(
        self,
        *,
        job_id: UUID,
        status: str,
        stage_progress: PipelineStageProgress,
        processed: int,
        failed: int,
        error_message: str | None = None,
        finished_at: datetime | None = None,
        duration: str | None = None,
    ) -> None:
        timestamp = datetime.now(UTC)
        with db_connection() as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    """
                    update pipeline_runs
                    set status = %s,
                        stage_progress_json = %s::jsonb,
                        processed = %s,
                        failed = %s,
                        error_message = %s,
                        finished_at = %s,
                        duration = %s,
                        updated_at = %s
                    where job_id = %s
                      and job_type = 'issue_detection'
                    """,
                    (
                        status,
                        json.dumps(stage_progress.model_dump(mode="json")),
                        processed,
                        failed,
                        error_message,
                        finished_at,
                        duration,
                        timestamp,
                        job_id,
                    ),
                )
            connection.commit()

    def create_cycle_issue_metrics_execution(
        self,
        *,
        cycle_id: UUID,
        platform: PlatformName,
    ) -> PipelineExecutionSummary | None:
        self.mark_stale_active_executions_failed(platform, job_type="full_pipeline")
        self.mark_stale_active_executions_failed(platform, job_type="issue_detection")
        self.mark_stale_active_executions_failed(platform, job_type="issue_metrics_refresh")
        timestamp = datetime.now(UTC)
        job_id = uuid4()
        with db_connection() as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    """
                    with cycle_state as (
                        select
                            count(*) filter (
                                where job_type = 'full_pipeline'
                                  and status in ('queued', 'pending', 'running')
                            ) as active_full_pipeline_count,
                            count(*) filter (
                                where job_type = 'issue_detection'
                                  and status = 'succeeded'
                            ) as issue_detection_succeeded_count,
                            count(*) filter (
                                where job_type = 'issue_metrics_refresh'
                                  and status in ('queued', 'pending', 'running')
                            ) as active_issue_metrics_count,
                            case
                                when count(*) filter (
                                    where job_type = 'full_pipeline'
                                      and execution_type = 'scheduled'
                                ) > 0 then 'scheduled'
                                else 'manual_once'
                            end as execution_type
                        from pipeline_runs
                        where cycle_id = %s
                          and platform = %s
                    )
                    insert into pipeline_runs (
                        job_id, cycle_id, platform, execution_type, job_type, target_account_id,
                        target_account, status, started_at, stage_progress_json, processed, failed,
                        created_at, updated_at
                    )
                    select
                        %s, %s, %s, cycle_state.execution_type, 'issue_metrics_refresh', null,
                        'Issue Metrics Refresh', 'queued', %s, %s::jsonb, 0, 0,
                        %s, %s
                    from cycle_state
                    where cycle_state.active_full_pipeline_count = 0
                      and cycle_state.issue_detection_succeeded_count > 0
                      and cycle_state.active_issue_metrics_count = 0
                    on conflict do nothing
                    returning job_id, cycle_id, platform, execution_type, job_type, target_account_id,
                              target_account, status, assigned_worker, started_at, finished_at,
                              stage_progress_json, duration, error_message, found, new_count,
                              processed, failed
                    """,
                    (
                        cycle_id,
                        platform,
                        job_id,
                        cycle_id,
                        platform,
                        timestamp,
                        json.dumps({}),
                        timestamp,
                        timestamp,
                    ),
                )
                row = cursor.fetchone()
            connection.commit()
        if row is None:
            return None
        return PipelineExecutionSummary(
            job_id=row[0],
            cycle_id=row[1],
            execution_type=str(row[3]),
            job_type=str(row[4]),
            target_account_id=row[5],
            target_account=row[6],
            status=str(row[7]),
            assigned_worker=row[8],
            started_at=row[9],
            finished_at=row[10],
            stage_progress=row[11] if isinstance(row[11], dict) else None,
            duration=row[12],
            error_message=row[13],
            found=row[14],
            new=row[15],
            processed=row[16],
            failed=row[17],
        )

    def update_issue_metrics_execution(
        self,
        *,
        job_id: UUID,
        status: str,
        stage_progress: PipelineStageProgress,
        processed: int,
        failed: int,
        error_message: str | None = None,
        finished_at: datetime | None = None,
        duration: str | None = None,
    ) -> None:
        timestamp = datetime.now(UTC)
        with db_connection() as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    """
                    update pipeline_runs
                    set status = %s,
                        stage_progress_json = %s::jsonb,
                        processed = %s,
                        failed = %s,
                        error_message = %s,
                        finished_at = %s,
                        duration = %s,
                        updated_at = %s
                    where job_id = %s
                      and job_type = 'issue_metrics_refresh'
                    """,
                    (
                        status,
                        json.dumps(stage_progress.model_dump(mode="json")),
                        processed,
                        failed,
                        error_message,
                        finished_at,
                        duration,
                        timestamp,
                        job_id,
                    ),
                )
            connection.commit()

    def create_cycle_comment_enrichment_execution(
        self,
        *,
        cycle_id: UUID,
        platform: PlatformName,
        require_issue_detection: bool,
    ) -> PipelineExecutionSummary | None:
        self.mark_stale_active_executions_failed(platform, job_type="full_pipeline")
        self.mark_stale_active_executions_failed(platform, job_type="content_enrichment")
        self.mark_stale_active_executions_failed(platform, job_type="issue_detection")
        self.mark_stale_active_executions_failed(platform, job_type="comment_enrichment")
        timestamp = datetime.now(UTC)
        job_id = uuid4()
        with db_connection() as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    """
                    with cycle_state as (
                        select
                            count(*) filter (
                                where job_type = 'full_pipeline'
                                  and status in ('queued', 'pending', 'running')
                            ) as active_full_pipeline_count,
                            count(*) filter (where job_type = 'full_pipeline') as full_pipeline_count,
                            count(*) filter (
                                where job_type = 'content_enrichment'
                                  and status = 'succeeded'
                            ) as content_enrichment_succeeded_count,
                            count(*) filter (
                                where job_type = 'issue_detection'
                                  and status = 'succeeded'
                            ) as issue_detection_succeeded_count,
                            count(*) filter (
                                where job_type in ('content_enrichment', 'issue_detection', 'comment_enrichment')
                                  and status in ('queued', 'pending', 'running')
                            ) as active_global_job_count,
                            case
                                when count(*) filter (
                                    where job_type = 'full_pipeline'
                                      and execution_type = 'scheduled'
                                ) > 0 then 'scheduled'
                                else 'manual_once'
                            end as execution_type
                        from pipeline_runs
                        where cycle_id = %s
                          and platform = %s
                    )
                    insert into pipeline_runs (
                        job_id, cycle_id, platform, execution_type, job_type, target_account_id,
                        target_account, status, started_at, stage_progress_json, processed, failed,
                        created_at, updated_at
                    )
                    select
                        %s, %s, %s, cycle_state.execution_type, 'comment_enrichment', null,
                        'Global Comment Enrichment', 'queued', %s, %s::jsonb, 0, 0,
                        %s, %s
                    from cycle_state
                    where cycle_state.active_full_pipeline_count = 0
                      and cycle_state.full_pipeline_count > 0
                      and cycle_state.content_enrichment_succeeded_count > 0
                      and cycle_state.active_global_job_count = 0
                      and (
                          %s = false
                          or cycle_state.issue_detection_succeeded_count > 0
                      )
                    on conflict do nothing
                    returning job_id, cycle_id, platform, execution_type, job_type, target_account_id,
                              target_account, status, assigned_worker, started_at, finished_at,
                              stage_progress_json, duration, error_message, found, new_count,
                              processed, failed
                    """,
                    (
                        cycle_id,
                        platform,
                        job_id,
                        cycle_id,
                        platform,
                        timestamp,
                        json.dumps({}),
                        timestamp,
                        timestamp,
                        require_issue_detection,
                    ),
                )
                row = cursor.fetchone()
            connection.commit()
        if row is None:
            return None
        return PipelineExecutionSummary(
            job_id=row[0],
            cycle_id=row[1],
            execution_type=str(row[3]),
            job_type=str(row[4]),
            target_account_id=row[5],
            target_account=row[6],
            status=str(row[7]),
            assigned_worker=row[8],
            started_at=row[9],
            finished_at=row[10],
            stage_progress=row[11] if isinstance(row[11], dict) else None,
            duration=row[12],
            error_message=row[13],
            found=row[14],
            new=row[15],
            processed=row[16],
            failed=row[17],
        )

    def update_comment_enrichment_execution(
        self,
        *,
        job_id: UUID,
        status: str,
        stage_progress: PipelineStageProgress,
        processed: int,
        failed: int,
        error_message: str | None = None,
        finished_at: datetime | None = None,
        duration: str | None = None,
    ) -> None:
        timestamp = datetime.now(UTC)
        with db_connection() as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    """
                    update pipeline_runs
                    set status = %s,
                        stage_progress_json = %s::jsonb,
                        processed = %s,
                        failed = %s,
                        error_message = %s,
                        finished_at = %s,
                        duration = %s,
                        updated_at = %s
                    where job_id = %s
                      and job_type = 'comment_enrichment'
                    """,
                    (
                        status,
                        json.dumps(stage_progress.model_dump(mode="json")),
                        processed,
                        failed,
                        error_message,
                        finished_at,
                        duration,
                        timestamp,
                        job_id,
                    ),
                )
            connection.commit()


pipeline_store = DatabasePipelineStore()
