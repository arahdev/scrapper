import json
from datetime import UTC, datetime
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
                        json.dumps(result) if result is not None else None,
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
