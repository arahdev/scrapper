import json
from datetime import UTC, datetime
from typing import Any
from uuid import UUID, uuid4

from app.db import db_connection
from app.schemas.jobs import ExtractionMode, JobResponse, ServiceName


def _row_to_job(row: tuple[object, ...]) -> JobResponse:
    result = row[6]
    if isinstance(result, str):
        result = json.loads(result)
    return JobResponse(
        job_id=row[0],
        service=str(row[1]),
        status=str(row[2]),
        target_url=str(row[3]),
        extraction_mode=str(row[4]),
        created_at=row[5],
        result=result,
        error=row[7],
        updated_at=row[8],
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

    for key in ("rows", "raw_rows", "source_raw_rows", "transform_debug"):
        if key in result and isinstance(result.get(key), list):
            summary[f"{key}_count"] = len(result.get(key) or [])

    if isinstance(result.get("scroll_plan"), dict):
        summary["scroll_plan"] = result.get("scroll_plan")

    scroll_summary = _summarize_scroll_payload(result.get("scroll"))
    if scroll_summary is not None:
        summary["scroll"] = scroll_summary

    active_candidate = result.get("active_candidate")
    if isinstance(active_candidate, dict):
        candidate_keys = ("selector", "row_count", "area", "score")
        summary["active_candidate"] = {
            key: active_candidate.get(key) for key in candidate_keys if key in active_candidate
        }

    return summary or {}


class DatabaseJobStore:
    def has_active_jobs(self, service: ServiceName) -> bool:
        with db_connection() as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    """
                    select 1
                    from social_extraction_jobs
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
        with db_connection() as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    """
                    select job_id, platform, status, target_url, coalesce(extraction_mode, job_type),
                           created_at, result_json, error_message, updated_at
                    from social_extraction_jobs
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
        target_account_id: UUID | None = None,
        config_id: UUID | None = None,
    ) -> JobResponse:
        job_id = uuid4()
        now = datetime.now(UTC)
        with db_connection() as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    """
                    insert into social_extraction_jobs (
                        job_id, platform, job_type, target_account_id, status, target_url,
                        extraction_mode, config_id, created_at, updated_at
                    ) values (
                        %s, %s, %s, %s, %s, %s, %s, %s, %s, %s
                    )
                    returning job_id, platform, status, target_url, coalesce(extraction_mode, job_type),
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
                        now,
                        now,
                    ),
                )
                row = cursor.fetchone()
            connection.commit()
        return _row_to_job(row)

    def get(self, job_id: UUID) -> JobResponse | None:
        with db_connection() as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    """
                    select job_id, platform, status, target_url, coalesce(extraction_mode, job_type),
                           created_at, result_json, error_message, updated_at
                    from social_extraction_jobs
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
                    update social_extraction_jobs
                    set status = %s,
                        result_json = %s::jsonb,
                        error_message = %s,
                        started_at = coalesce(%s, started_at),
                        finished_at = coalesce(%s::timestamptz, finished_at),
                        updated_at = %s
                    where job_id = %s
                    returning job_id, platform, status, target_url, coalesce(extraction_mode, job_type),
                              created_at, result_json, error_message, updated_at
                    """,
                    (
                        status,
                        json.dumps(summarized_result) if summarized_result is not None else None,
                        error,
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
