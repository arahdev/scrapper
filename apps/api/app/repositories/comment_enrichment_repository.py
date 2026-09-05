from __future__ import annotations

import json
from datetime import UTC, datetime
from typing import Any
from uuid import UUID, uuid4

from psycopg.errors import UniqueViolation

from app.config import settings
from app.db import db_connection
from app.features.comment_enrichment.schemas import CommentEnrichmentStep, CommentEnrichmentRunMode
from app.features.shared.platforms import PlatformName

PROCESSING_STALE_INTERVAL = "30 minutes"
ACTIVE_JOB_STATES = ("QUEUED", "RUNNING")


class CommentEnrichmentAlreadyRunningError(Exception):
    pass


def _format_duration(started_at: datetime, finished_at: datetime) -> str:
    total_seconds = max(0, int((finished_at - started_at).total_seconds()))
    minutes, seconds = divmod(total_seconds, 60)
    hours, minutes = divmod(minutes, 60)
    if hours > 0:
        return f"{hours}j {minutes}m"
    if minutes > 0:
        return f"{minutes}m {seconds}d"
    return f"{seconds}d"


def _active_job_stale_interval() -> str:
    return f"{settings.comment_enrich_job_stale_after_minutes} minutes"


def _is_stale_processing(status: str | None, updated_at: datetime | None, now: datetime) -> bool:
    if status != "PROCESSING" or updated_at is None:
        return False
    if updated_at.tzinfo is None:
        updated_at = updated_at.replace(tzinfo=UTC)
    return (now - updated_at).total_seconds() >= 30 * 60


def _planned_steps_for_row(
    *,
    steps: list[CommentEnrichmentStep],
    statuses: dict[str, str | None],
    updated_at: datetime | None,
    force_reprocess: bool,
    retry_failed: bool,
    now: datetime,
) -> list[CommentEnrichmentStep]:
    planned: list[CommentEnrichmentStep] = []
    for step in steps:
        status = statuses.get(step)
        if force_reprocess:
            planned.append(step)
        elif retry_failed:
            if status == "FAILED":
                planned.append(step)
        elif status in {None, "PENDING", "FAILED"} or _is_stale_processing(status, updated_at, now):
            planned.append(step)
    return planned


def _candidate_status_clause(steps: list[CommentEnrichmentStep], *, force_reprocess: bool, retry_failed: bool) -> str:
    if force_reprocess:
        return "true"
    clauses: list[str] = []
    for step in steps:
        column = f"{step}_status"
        if retry_failed:
            clauses.append(f"e.{column} = 'FAILED'")
        else:
            clauses.append(
                f"""(
                    e.id is null
                    or e.{column} in ('PENDING', 'FAILED')
                    or (
                        e.{column} = 'PROCESSING'
                        and e.updated_at < now() - %s::interval
                    )
                )"""
            )
    return " or ".join(clauses) if clauses else "false"


def _candidate_status_params(steps: list[CommentEnrichmentStep], *, force_reprocess: bool, retry_failed: bool) -> list[Any]:
    if force_reprocess or retry_failed:
        return []
    return [PROCESSING_STALE_INTERVAL for _step in steps]


def mark_stale_comment_enrichment_jobs_failed() -> int:
    finished_at = datetime.now(UTC)
    with db_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                update comment_enrichment_jobs
                set status = 'FAILED',
                    current_step = coalesce(current_step, 'completed'),
                    error_message = coalesce(error_message, %s),
                    finished_at = %s,
                    duration = case
                        when started_at is not null then %s
                        else duration
                    end,
                    updated_at = %s
                where status in ('QUEUED', 'RUNNING')
                  and updated_at < now() - %s::interval
                """,
                (
                    "Marked failed automatically: stale comment enrichment job exceeded active timeout.",
                    finished_at,
                    "stale",
                    finished_at,
                    _active_job_stale_interval(),
                ),
            )
            count = cursor.rowcount
        connection.commit()
    return int(count or 0)


def create_comment_enrichment_job(
    *,
    platform: PlatformName,
    run_mode: CommentEnrichmentRunMode,
    requested_steps: list[CommentEnrichmentStep],
    max_items: int,
    force_reprocess: bool,
    retry_failed: bool,
    payload: dict[str, Any],
    job_id: UUID | None = None,
    celery_task_id: str | None = None,
) -> UUID:
    mark_stale_comment_enrichment_jobs_failed()
    effective_job_id = job_id or uuid4()
    now = datetime.now(UTC)
    try:
        with db_connection() as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    """
                    insert into comment_enrichment_jobs (
                        job_id, celery_task_id, platform, run_mode, status, current_step,
                        requested_steps, max_items, force_reprocess, retry_failed,
                        payload_json, created_at, updated_at
                    ) values (
                        %s, %s, %s, %s, 'QUEUED', null,
                        %s, %s, %s, %s,
                        %s::jsonb, %s, %s
                    )
                    """,
                    (
                        effective_job_id,
                        celery_task_id,
                        platform,
                        run_mode,
                        requested_steps,
                        max_items,
                        force_reprocess,
                        retry_failed,
                        json.dumps(payload),
                        now,
                        now,
                    ),
                )
            connection.commit()
    except UniqueViolation as exc:
        raise CommentEnrichmentAlreadyRunningError("Comment enrichment lain masih queued/running.") from exc
    return effective_job_id


def mark_comment_enrichment_job_started(job_id: UUID) -> None:
    now = datetime.now(UTC)
    with db_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                update comment_enrichment_jobs
                set status = 'RUNNING',
                    started_at = coalesce(started_at, %s),
                    updated_at = %s
                where job_id = %s
                """,
                (now, now, job_id),
            )
        connection.commit()


def update_comment_enrichment_job_progress(
    *,
    job_id: UUID,
    current_step: str | None,
    selected: int,
    processed: int,
    failed: int,
) -> None:
    progress = 100.0 if selected <= 0 else round(min(100.0, (processed / selected) * 100), 2)
    now = datetime.now(UTC)
    with db_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                update comment_enrichment_jobs
                set current_step = %s,
                    selected_count = %s,
                    processed_count = %s,
                    failed_count = %s,
                    progress_percentage = %s,
                    updated_at = %s
                where job_id = %s
                """,
                (current_step, selected, processed, failed, progress, now, job_id),
            )
        connection.commit()


def mark_comment_enrichment_job_succeeded(*, job_id: UUID, result: dict[str, Any]) -> None:
    now = datetime.now(UTC)
    with db_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                select coalesce(started_at, created_at)
                from comment_enrichment_jobs
                where job_id = %s
                """,
                (job_id,),
            )
            row = cursor.fetchone()
            started_at = row[0] if row else now
            cursor.execute(
                """
                update comment_enrichment_jobs
                set status = 'SUCCEEDED',
                    current_step = 'completed',
                    processed_count = %s,
                    failed_count = %s,
                    progress_percentage = 100,
                    result_json = %s::jsonb,
                    error_message = null,
                    finished_at = %s,
                    duration = %s,
                    updated_at = %s
                where job_id = %s
                """,
                (
                    int(result.get("processed") or 0),
                    int(result.get("failed") or 0),
                    json.dumps(result),
                    now,
                    _format_duration(started_at, now),
                    now,
                    job_id,
                ),
            )
        connection.commit()


def mark_comment_enrichment_job_failed(*, job_id: UUID, error_message: str) -> None:
    now = datetime.now(UTC)
    with db_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                select coalesce(started_at, created_at)
                from comment_enrichment_jobs
                where job_id = %s
                """,
                (job_id,),
            )
            row = cursor.fetchone()
            started_at = row[0] if row else now
            cursor.execute(
                """
                update comment_enrichment_jobs
                set status = 'FAILED',
                    error_message = %s,
                    finished_at = %s,
                    duration = %s,
                    updated_at = %s
                where job_id = %s
                """,
                (error_message, now, _format_duration(started_at, now), now, job_id),
            )
        connection.commit()


def latest_comment_enrichment_job(platform: PlatformName) -> dict[str, Any] | None:
    mark_stale_comment_enrichment_jobs_failed()
    with db_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                select job_id, celery_task_id, platform, run_mode, status, current_step,
                       requested_steps, max_items, force_reprocess, retry_failed,
                       selected_count, processed_count, failed_count, progress_percentage,
                       started_at, finished_at, duration, error_message
                from comment_enrichment_jobs
                where platform = %s
                order by case when status in ('QUEUED', 'RUNNING') then 0 else 1 end,
                         coalesce(started_at, created_at) desc,
                         created_at desc
                limit 1
                """,
                (platform,),
            )
            row = cursor.fetchone()
    if row is None:
        return None
    return {
        "job_id": row[0],
        "celery_task_id": row[1],
        "platform": row[2],
        "run_mode": row[3],
        "status": row[4],
        "current_step": row[5],
        "requested_steps": list(row[6] or []),
        "max_items": int(row[7] or 0),
        "force_reprocess": bool(row[8]),
        "retry_failed": bool(row[9]),
        "selected": int(row[10] or 0),
        "processed": int(row[11] or 0),
        "failed": int(row[12] or 0),
        "progress_percentage": float(row[13] or 0),
        "started_at": row[14],
        "finished_at": row[15],
        "duration": row[16],
        "error_message": row[17],
    }


def count_comment_enrichment_candidates(
    *,
    platform: PlatformName,
    steps: list[CommentEnrichmentStep],
    force_reprocess: bool = False,
    retry_failed: bool = False,
) -> int:
    where_clause = _candidate_status_clause(steps, force_reprocess=force_reprocess, retry_failed=retry_failed)
    params = _candidate_status_params(steps, force_reprocess=force_reprocess, retry_failed=retry_failed)
    with db_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                f"""
                select count(*)
                from social_comments c
                left join social_comment_enrichments e
                  on e.comment_id = c.id
                where c.platform = %s
                  and c.comment_text is not null
                  and btrim(c.comment_text) <> ''
                  and ({where_clause})
                """,
                (platform, *params),
            )
            row = cursor.fetchone()
    return int(row[0] or 0)


def claim_comment_enrichment_candidates(
    *,
    platform: PlatformName,
    steps: list[CommentEnrichmentStep],
    limit: int,
    force_reprocess: bool = False,
    retry_failed: bool = False,
) -> list[dict[str, Any]]:
    if limit <= 0 or not steps:
        return []

    where_clause = _candidate_status_clause(steps, force_reprocess=force_reprocess, retry_failed=retry_failed)
    params = _candidate_status_params(steps, force_reprocess=force_reprocess, retry_failed=retry_failed)
    now = datetime.now(UTC)
    claimed: list[dict[str, Any]] = []
    with db_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                f"""
                select c.id, c.content_id, c.comment_text, e.id,
                       e.sentiment_status, e.emotion_status, e.embedding_status, e.updated_at
                from social_comments c
                join social_contents content
                  on content.id = c.content_id
                 and content.platform = c.platform
                left join social_comment_enrichments e
                  on e.comment_id = c.id
                where c.platform = %s
                  and c.comment_text is not null
                  and btrim(c.comment_text) <> ''
                  and ({where_clause})
                order by coalesce(content.published_at, content.created_at) desc nulls last,
                         content.id desc,
                         c.commented_at asc nulls last,
                         c.id asc
                limit %s
                for update of c skip locked
                """,
                (platform, *params, limit),
            )
            rows = cursor.fetchall()
            for row in rows:
                statuses = {
                    "sentiment": row[4],
                    "emotion": row[5],
                    "embedding": row[6],
                }
                plan_steps = _planned_steps_for_row(
                    steps=steps,
                    statuses=statuses,
                    updated_at=row[7],
                    force_reprocess=force_reprocess,
                    retry_failed=retry_failed,
                    now=now,
                )
                if not plan_steps:
                    continue
                next_statuses = {
                    step: ("PROCESSING" if step in plan_steps else (statuses.get(step) or "PENDING"))
                    for step in ("sentiment", "emotion", "embedding")
                }
                cursor.execute(
                    """
                    insert into social_comment_enrichments (
                        comment_id, sentiment_status, emotion_status, embedding_status,
                        enrichment_version, created_at, updated_at
                    ) values (
                        %s, %s, %s, %s,
                        %s, %s, %s
                    )
                    on conflict (comment_id) do update
                    set sentiment_status = excluded.sentiment_status,
                        emotion_status = excluded.emotion_status,
                        embedding_status = excluded.embedding_status,
                        enrichment_version = excluded.enrichment_version,
                        sentiment_error_message = case
                            when excluded.sentiment_status = 'PROCESSING' then null
                            else social_comment_enrichments.sentiment_error_message
                        end,
                        emotion_error_message = case
                            when excluded.emotion_status = 'PROCESSING' then null
                            else social_comment_enrichments.emotion_error_message
                        end,
                        embedding_error_message = case
                            when excluded.embedding_status = 'PROCESSING' then null
                            else social_comment_enrichments.embedding_error_message
                        end,
                        updated_at = excluded.updated_at
                    """,
                    (
                        int(row[0]),
                        next_statuses["sentiment"],
                        next_statuses["emotion"],
                        next_statuses["embedding"],
                        settings.comment_enrichment_version,
                        now,
                        now,
                    ),
                )
                claimed.append(
                    {
                        "id": int(row[0]),
                        "content_id": int(row[1]),
                        "comment_text": str(row[2]),
                        "plan_steps": plan_steps,
                    }
                )
        connection.commit()
    return claimed


def save_comment_sentiment_results(*, results: list[dict[str, Any]]) -> None:
    if not results:
        return
    now = datetime.now(UTC)
    with db_connection() as connection:
        with connection.cursor() as cursor:
            cursor.executemany(
                """
                update social_comment_enrichments
                set sentiment = %s,
                    sentiment_score = %s,
                    sentiment_model = %s,
                    sentiment_status = 'DONE',
                    sentiment_error_message = null,
                    processed_at = %s,
                    updated_at = %s
                where comment_id = %s
                """,
                [
                    (
                        item["sentiment"],
                        item["sentiment_score"],
                        item["sentiment_model"],
                        now,
                        now,
                        int(item["comment_id"]),
                    )
                    for item in results
                ],
            )
        connection.commit()


def save_comment_emotion_results(*, results: list[dict[str, Any]]) -> None:
    if not results:
        return
    now = datetime.now(UTC)
    with db_connection() as connection:
        with connection.cursor() as cursor:
            cursor.executemany(
                """
                update social_comment_enrichments
                set emotion = %s,
                    emotion_score = %s,
                    emotion_model = %s,
                    emotion_status = 'DONE',
                    emotion_error_message = null,
                    processed_at = %s,
                    updated_at = %s
                where comment_id = %s
                """,
                [
                    (
                        item["emotion"],
                        item["emotion_score"],
                        item["emotion_model"],
                        now,
                        now,
                        int(item["comment_id"]),
                    )
                    for item in results
                ],
            )
        connection.commit()


def save_comment_embedding_results(*, results: list[dict[str, Any]]) -> None:
    if not results:
        return
    now = datetime.now(UTC)
    with db_connection() as connection:
        with connection.cursor() as cursor:
            cursor.executemany(
                """
                update social_comment_enrichments
                set embedding = %s,
                    embedding_model = %s,
                    embedding_status = 'DONE',
                    embedding_error_message = null,
                    processed_at = %s,
                    updated_at = %s
                where comment_id = %s
                """,
                [
                    (
                        item["embedding"],
                        item["embedding_model"],
                        now,
                        now,
                        int(item["comment_id"]),
                    )
                    for item in results
                ],
            )
        connection.commit()


def mark_comment_step_failed(*, comment_ids: list[int], step: CommentEnrichmentStep, error_message: str) -> None:
    if not comment_ids:
        return
    status_column = f"{step}_status"
    error_column = f"{step}_error_message"
    now = datetime.now(UTC)
    with db_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                f"""
                update social_comment_enrichments
                set {status_column} = 'FAILED',
                    {error_column} = %s,
                    updated_at = %s
                where comment_id = any(%s::bigint[])
                """,
                (error_message[:2000], now, comment_ids),
            )
        connection.commit()


def mark_comment_steps_skipped(
    *,
    comment_ids: list[int],
    steps: list[CommentEnrichmentStep],
    reason: str,
) -> None:
    if not comment_ids or not steps:
        return
    assignments: list[str] = []
    for step in dict.fromkeys(steps):
        if step == "sentiment":
            assignments.extend(
                [
                    "sentiment = null",
                    "sentiment_score = null",
                    "sentiment_model = null",
                    "sentiment_status = 'SKIPPED'",
                    "sentiment_error_message = %s",
                ]
            )
        elif step == "emotion":
            assignments.extend(
                [
                    "emotion = null",
                    "emotion_score = null",
                    "emotion_model = null",
                    "emotion_status = 'SKIPPED'",
                    "emotion_error_message = %s",
                ]
            )
        elif step == "embedding":
            assignments.extend(
                [
                    "embedding = null",
                    "embedding_model = null",
                    "embedding_status = 'SKIPPED'",
                    "embedding_error_message = %s",
                ]
            )
    if not assignments:
        return
    now = datetime.now(UTC)
    set_clause = ",\n                    ".join([*assignments, "processed_at = %s", "updated_at = %s"])
    reason_params = [reason[:2000] for _step in dict.fromkeys(steps)]
    with db_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                f"""
                update social_comment_enrichments
                set {set_clause}
                where comment_id = any(%s::bigint[])
                """,
                (*reason_params, now, now, comment_ids),
            )
        connection.commit()


def get_comment_enrichment_summary(*, platform: PlatformName) -> dict[str, Any]:
    with db_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                with base as (
                    select
                        c.id,
                        coalesce(e.sentiment_status, 'PENDING') as sentiment_status,
                        coalesce(e.emotion_status, 'PENDING') as emotion_status,
                        coalesce(e.embedding_status, 'PENDING') as embedding_status
                    from social_comments c
                    left join social_comment_enrichments e
                      on e.comment_id = c.id
                    where c.platform = %s
                      and c.comment_text is not null
                      and btrim(c.comment_text) <> ''
                )
                select
                    count(*)::integer as total_comments,
                    count(*) filter (
                        where sentiment_status not in ('DONE', 'SKIPPED')
                           or emotion_status not in ('DONE', 'SKIPPED')
                           or embedding_status not in ('DONE', 'SKIPPED')
                    )::integer as pending_enrichment,
                    count(*) filter (
                        where sentiment_status = 'DONE'
                          and emotion_status = 'DONE'
                          and embedding_status = 'DONE'
                    )::integer as processed,
                    count(*) filter (
                        where sentiment_status = 'FAILED'
                           or emotion_status = 'FAILED'
                           or embedding_status = 'FAILED'
                    )::integer as failed,
                    count(*) filter (
                        where sentiment_status = 'SKIPPED'
                           or emotion_status = 'SKIPPED'
                           or embedding_status = 'SKIPPED'
                    )::integer as skipped,
                    count(*) filter (where sentiment_status not in ('DONE', 'FAILED', 'SKIPPED'))::integer as sentiment_pending,
                    count(*) filter (where sentiment_status = 'DONE')::integer as sentiment_done,
                    count(*) filter (where sentiment_status = 'FAILED')::integer as sentiment_failed,
                    count(*) filter (where sentiment_status = 'SKIPPED')::integer as sentiment_skipped,
                    count(*) filter (where emotion_status not in ('DONE', 'FAILED', 'SKIPPED'))::integer as emotion_pending,
                    count(*) filter (where emotion_status = 'DONE')::integer as emotion_done,
                    count(*) filter (where emotion_status = 'FAILED')::integer as emotion_failed,
                    count(*) filter (where emotion_status = 'SKIPPED')::integer as emotion_skipped,
                    count(*) filter (where embedding_status not in ('DONE', 'FAILED', 'SKIPPED'))::integer as embedding_pending,
                    count(*) filter (where embedding_status = 'DONE')::integer as embedding_done,
                    count(*) filter (where embedding_status = 'FAILED')::integer as embedding_failed,
                    count(*) filter (where embedding_status = 'SKIPPED')::integer as embedding_skipped
                from base
                """,
                (platform,),
            )
            row = cursor.fetchone()
    if row is None:
        return {}
    return {
        "total_comments": int(row[0] or 0),
        "pending_enrichment": int(row[1] or 0),
        "processed": int(row[2] or 0),
        "failed": int(row[3] or 0),
        "skipped": int(row[4] or 0),
        "sentiment": {
            "pending": int(row[5] or 0),
            "done": int(row[6] or 0),
            "failed": int(row[7] or 0),
            "skipped": int(row[8] or 0),
        },
        "emotion": {
            "pending": int(row[9] or 0),
            "done": int(row[10] or 0),
            "failed": int(row[11] or 0),
            "skipped": int(row[12] or 0),
        },
        "embedding": {
            "pending": int(row[13] or 0),
            "done": int(row[14] or 0),
            "failed": int(row[15] or 0),
            "skipped": int(row[16] or 0),
        },
    }


def list_recent_comment_enrichments(*, platform: PlatformName, limit: int = 20) -> list[dict[str, Any]]:
    safe_limit = max(1, min(limit, 100))
    with db_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                select c.id, c.content_id, c.username, c.comment_text,
                       e.sentiment, e.sentiment_score, e.sentiment_model,
                       coalesce(e.sentiment_status, 'PENDING') as sentiment_status,
                       e.sentiment_error_message,
                       e.emotion, e.emotion_score, e.emotion_model,
                       coalesce(e.emotion_status, 'PENDING') as emotion_status,
                       e.emotion_error_message,
                       e.embedding_model,
                       coalesce(e.embedding_status, 'PENDING') as embedding_status,
                       e.embedding_error_message,
                       e.enrichment_version, e.processed_at, e.updated_at
                from social_comments c
                join social_comment_enrichments e
                  on e.comment_id = c.id
                where c.platform = %s
                order by e.updated_at desc nulls last, c.id desc
                limit %s
                """,
                (platform, safe_limit),
            )
            rows = cursor.fetchall()
    return [
        {
            "comment_id": int(row[0]),
            "content_id": int(row[1]),
            "username": row[2],
            "comment_text": row[3],
            "sentiment": row[4],
            "sentiment_score": float(row[5]) if row[5] is not None else None,
            "sentiment_model": row[6],
            "sentiment_status": row[7],
            "sentiment_error_message": row[8],
            "emotion": row[9],
            "emotion_score": float(row[10]) if row[10] is not None else None,
            "emotion_model": row[11],
            "emotion_status": row[12],
            "emotion_error_message": row[13],
            "embedding_model": row[14],
            "embedding_status": row[15],
            "embedding_error_message": row[16],
            "enrichment_version": row[17],
            "processed_at": row[18],
            "updated_at": row[19],
        }
        for row in rows
    ]
