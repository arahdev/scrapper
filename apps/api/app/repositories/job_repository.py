import json
from datetime import UTC, datetime
from typing import Any
from uuid import UUID, uuid4

from app.config import settings
from app.db import db_connection
from app.features.jobs.schemas import (
    ExtractionJobDetailListResponse,
    ExtractionJobDetailResponse,
    ExtractionMode,
    JobResponse,
    ServiceName,
)


def _row_to_job(row: tuple[object, ...]) -> JobResponse:
    result = row[7]
    if isinstance(result, str):
        result = json.loads(result)
    return JobResponse(
        job_id=row[0],
        service=str(row[1]),
        status=str(row[2]),
        assigned_worker=row[3],
        target_url=str(row[4]),
        extraction_mode=str(row[5]),
        created_at=row[6],
        result=result,
        error=row[8],
        updated_at=row[9],
    )


def _summarize_scroll_payload(scroll: Any) -> dict[str, Any] | None:
    if not isinstance(scroll, dict):
        return None
    keys = (
        "target",
        "target_class",
        "before_top",
        "after_top",
        "max_top",
        "deepest_top",
        "requested_top",
        "row_count_before",
        "row_count_after",
        "scroll_height_before",
        "scroll_height_after",
        "attempts",
        "waited_for_growth",
        "moved",
        "reached_end",
    )
    summary = {key: scroll.get(key) for key in keys if key in scroll}
    return summary or None


def _summarize_job_result(result: Any) -> dict[str, Any] | None:
    if result is None:
        return None
    if not isinstance(result, dict):
        return {"value": result}

    summary: dict[str, Any] = {}
    direct_keys = (
        "url",
        "title",
        "candidate_count",
        "active_index",
        "extracted_row_count",
        "source_row_count",
        "next_button_selector",
        "extraction_mode",
        "headless",
        "message",
        "worker_busy",
        "worker_queued_tasks",
        "worker_current_action",
        "worker_action_started_at",
        "worker_last_completed_at",
        "worker_last_error",
        "worker_queue_depth",
    )
    for key in direct_keys:
        if key in result:
            summary[key] = result.get(key)

    for key in ("rows", "raw_rows", "source_raw_rows", "processing_rows", "transform_debug"):
        if key in result and isinstance(result.get(key), list):
            summary[f"{key}_count"] = len(result.get(key) or [])

    if isinstance(result.get("scroll_plan"), dict):
        summary["scroll_plan"] = result.get("scroll_plan")

    scroll_summary = _summarize_scroll_payload(result.get("scroll"))
    if scroll_summary is not None:
        summary["scroll"] = scroll_summary

    active_candidate = result.get("active_candidate")
    if isinstance(active_candidate, dict):
        candidate_keys = ("row_count", "area", "score")
        summary["active_candidate"] = {
            key: active_candidate.get(key) for key in candidate_keys if key in active_candidate
        }

    return summary or {}


class DatabaseJobStore:
    def mark_stale_active_jobs_failed(self, service: ServiceName | None = None) -> int:
        stale_after_hours = settings.content_crawl_job_stale_after_hours
        error_message = (
            f"Marked failed automatically: stale queued/running job exceeded "
            f"{stale_after_hours} hours"
        )
        with db_connection() as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    """
                    update content_crawl_jobs
                    set status = 'failed',
                        finished_at = now(),
                        updated_at = now(),
                        error_message = coalesce(error_message, %s)
                    where status in ('queued', 'running')
                      and coalesce(started_at, created_at) < now() - (%s * interval '1 hour')
                      and (%s::text is null or platform = %s)
                    """,
                    (error_message, stale_after_hours, service, service),
                )
                updated_count = cursor.rowcount
            connection.commit()
        return updated_count

    def has_active_jobs(self, service: ServiceName) -> bool:
        self.mark_stale_active_jobs_failed(service)
        with db_connection() as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    """
                    select 1
                    from content_crawl_jobs
                    where platform = %s
                      and status = any(%s::text[])
                    order by created_at desc, id desc
                    limit 1
                    """,
                    (service, ["queued", "running"]),
                )
                row = cursor.fetchone()
        return row is not None

    def list(self) -> list[JobResponse]:
        self.mark_stale_active_jobs_failed()
        with db_connection() as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    """
                    select job_id, platform, status, assigned_worker, target_url, coalesce(extraction_mode, job_type),
                           created_at, result_json, error_message, updated_at
                    from content_crawl_jobs
                    where job_id is not null
                    order by created_at desc, id desc
                    limit 100
                    """
                )
                rows = cursor.fetchall()
        return [_row_to_job(row) for row in rows]

    def create(
        self,
        *,
        service: ServiceName,
        target_url: str,
        extraction_mode: ExtractionMode,
        target_account_id: int | None = None,
        config_id: UUID | None = None,
        pipeline_job_id: UUID | None = None,
        assigned_worker: str | None = None,
    ) -> JobResponse:
        job_id = uuid4()
        now = datetime.now(UTC)
        with db_connection() as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    """
                    insert into content_crawl_jobs (
                        job_id, platform, job_type, target_account_id, status, target_url,
                        extraction_mode, config_id, pipeline_job_id, assigned_worker, created_at, updated_at
                    ) values (
                        %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s
                    )
                    returning job_id, platform, status, assigned_worker, target_url, coalesce(extraction_mode, job_type),
                              created_at, result_json, error_message, updated_at
                    """,
                    (
                        job_id,
                        service,
                        extraction_mode,
                        target_account_id,
                        "queued",
                        target_url,
                        extraction_mode,
                        config_id,
                        pipeline_job_id,
                        assigned_worker,
                        now,
                        now,
                    ),
                )
                row = cursor.fetchone()
            connection.commit()
        return _row_to_job(row)

    def list_by_pipeline_job(
        self,
        *,
        pipeline_job_id: UUID,
        service: ServiceName,
        page: int = 1,
        page_size: int = 10,
    ) -> ExtractionJobDetailListResponse:
        safe_page = max(1, page)
        safe_page_size = max(1, min(page_size, 100))
        offset = (safe_page - 1) * safe_page_size

        def _build_response(rows: list[tuple[object, ...]], total_items: int) -> ExtractionJobDetailListResponse:
            items: list[ExtractionJobDetailResponse] = []
            for row in rows:
                started_at = row[4]
                finished_at = row[5]
                duration = None
                if started_at is not None and finished_at is not None:
                    total_seconds = max(0, int((finished_at - started_at).total_seconds()))
                    minutes, seconds = divmod(total_seconds, 60)
                    hours, minutes = divmod(minutes, 60)
                    if hours > 0:
                        duration = f"{hours}j {minutes}m"
                    elif minutes > 0:
                        duration = f"{minutes}m {seconds}d"
                    else:
                        duration = f"{seconds}d"
                items.append(
                    ExtractionJobDetailResponse(
                        job_id=row[0],
                        job_type=str(row[1]),
                        status=str(row[2]),
                        assigned_worker=row[3],
                        started_at=started_at,
                        finished_at=finished_at,
                        duration=duration,
                    )
                )
            total_pages = (total_items + safe_page_size - 1) // safe_page_size if total_items else 0
            return ExtractionJobDetailListResponse(
                items=items,
                page=safe_page,
                page_size=safe_page_size,
                total_items=total_items,
                total_pages=total_pages,
            )

        with db_connection() as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    """
                    select count(*)
                    from content_crawl_jobs
                    where platform = %s and pipeline_job_id = %s
                    """,
                    (service, pipeline_job_id),
                )
                total_items = int(cursor.fetchone()[0] or 0)
                if total_items > 0:
                    cursor.execute(
                        """
                        select job_id, job_type, status, assigned_worker, started_at, finished_at
                        from content_crawl_jobs
                        where platform = %s and pipeline_job_id = %s
                        order by coalesce(started_at, created_at) desc, created_at desc, id desc
                        limit %s offset %s
                        """,
                        (service, pipeline_job_id, safe_page_size, offset),
                    )
                    return _build_response(cursor.fetchall(), total_items)

                cursor.execute(
                    """
                    select started_at, finished_at
                    from pipeline_runs
                    where platform = %s and job_id = %s
                    limit 1
                    """,
                    (service, pipeline_job_id),
                )
                pipeline_row = cursor.fetchone()
                if pipeline_row is None or pipeline_row[0] is None:
                    return ExtractionJobDetailListResponse(
                        items=[],
                        page=safe_page,
                        page_size=safe_page_size,
                        total_items=0,
                        total_pages=0,
                    )
                started_at = pipeline_row[0]
                finished_at = pipeline_row[1] or datetime.now(UTC)

                cursor.execute(
                    """
                    select count(*)
                    from content_crawl_jobs
                    where platform = %s
                      and created_at between %s and %s
                    """,
                    (service, started_at, finished_at),
                )
                legacy_total_items = int(cursor.fetchone()[0] or 0)
                cursor.execute(
                    """
                    select job_id, job_type, status, assigned_worker, started_at, finished_at
                    from content_crawl_jobs
                    where platform = %s
                      and created_at between %s and %s
                    order by coalesce(started_at, created_at) desc, created_at desc, id desc
                    limit %s offset %s
                    """,
                    (service, started_at, finished_at, safe_page_size, offset),
                )
                return _build_response(cursor.fetchall(), legacy_total_items)

    def get(self, job_id: UUID) -> JobResponse | None:
        with db_connection() as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    """
                    select job_id, platform, status, assigned_worker, target_url, coalesce(extraction_mode, job_type),
                           created_at, result_json, error_message, updated_at
                    from content_crawl_jobs
                    where job_id = %s
                    """,
                    (job_id,),
                )
                row = cursor.fetchone()
        return _row_to_job(row) if row else None

    def update(self, job_id: UUID, **changes: object) -> JobResponse:
        job = self.get(job_id)
        if job is None:
            raise KeyError(f"Job {job_id} not found")

        status = str(changes.get("status", job.status))
        assigned_worker = str(changes.get("assigned_worker", job.assigned_worker) or "") or None
        result = changes.get("result", job.result)
        error = changes.get("error", job.error)
        summarized_result = _summarize_job_result(result)
        updated_at = datetime.now(UTC)
        finished_at = updated_at if status in {"succeeded", "failed"} else None
        started_at = updated_at if status == "running" else None

        with db_connection() as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    """
                    update content_crawl_jobs
                    set status = %s,
                        result_json = %s::jsonb,
                        error_message = %s,
                        assigned_worker = %s,
                        started_at = coalesce(%s, started_at),
                        finished_at = coalesce(%s::timestamptz, finished_at),
                        updated_at = %s
                    where job_id = %s
                    returning job_id, platform, status, assigned_worker, target_url, coalesce(extraction_mode, job_type),
                              created_at, result_json, error_message, updated_at
                    """,
                    (
                        status,
                        json.dumps(summarized_result) if summarized_result is not None else None,
                        error,
                        assigned_worker,
                        started_at,
                        finished_at,
                        updated_at,
                        job_id,
                    ),
                )
                row = cursor.fetchone()
            connection.commit()
        return _row_to_job(row)


job_store = DatabaseJobStore()
