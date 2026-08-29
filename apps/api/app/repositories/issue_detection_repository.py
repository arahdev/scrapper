from __future__ import annotations

import json
from datetime import UTC, date, datetime, timedelta
from hashlib import sha1
from math import ceil
from typing import Any
from uuid import UUID, uuid4

from app.config import settings
from app.db import db_connection

PROCESSING_STALE_INTERVAL = "30 minutes"


class SocialIssueNotFoundError(Exception):
    pass


def _cluster_member_fingerprint(content_ids: list[int]) -> str:
    raw = ",".join(str(int(content_id)) for content_id in sorted(content_ids))
    return sha1(raw.encode("utf-8")).hexdigest()


def create_issue_detection_job(
    *,
    celery_task_id: str | None,
    platform: str,
    step: str,
    payload: dict[str, Any],
    retry_count: int,
) -> UUID:
    job_id = uuid4()
    now = datetime.now(UTC)
    with db_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                insert into issue_detection_jobs (
                    job_id, celery_task_id, platform, step, status, payload_json,
                    retry_count, started_at, created_at, updated_at
                ) values (
                    %s, %s, %s, %s, 'RUNNING', %s::jsonb,
                    %s, %s, %s, %s
                )
                """,
                (job_id, celery_task_id, platform, step, json.dumps(payload), retry_count, now, now, now),
            )
        connection.commit()
    return job_id


def mark_issue_detection_job_succeeded(
    *,
    job_id: UUID,
    result: dict[str, Any],
) -> None:
    with db_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                update issue_detection_jobs
                set status = 'SUCCEEDED',
                    result_json = %s::jsonb,
                    finished_at = now(),
                    updated_at = now()
                where job_id = %s
                """,
                (json.dumps(result), job_id),
            )
        connection.commit()


def mark_issue_detection_job_failed(
    *,
    job_id: UUID,
    error_message: str,
    retry_count: int,
    will_retry: bool,
) -> None:
    with db_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                update issue_detection_jobs
                set status = %s,
                    error_message = %s,
                    retry_count = %s,
                    finished_at = case when %s then null else now() end,
                    updated_at = now()
                where job_id = %s
                """,
                (
                    "RETRYING" if will_retry else "FAILED",
                    error_message[:2_000],
                    retry_count,
                    will_retry,
                    job_id,
                ),
            )
        connection.commit()


def add_issue_detection_job_tokens(
    *,
    job_id: UUID | None,
    input_token_count: int | None,
    output_token_count: int | None,
) -> None:
    if job_id is None or (input_token_count is None and output_token_count is None):
        return
    with db_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                update issue_detection_jobs
                set input_token_count = coalesce(input_token_count, 0) + coalesce(%s, 0),
                    output_token_count = coalesce(output_token_count, 0) + coalesce(%s, 0),
                    updated_at = now()
                where job_id = %s
                """,
                (input_token_count, output_token_count, job_id),
            )
        connection.commit()


def list_issue_detection_jobs(*, platform: str, limit: int = 20) -> list[dict[str, Any]]:
    with db_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                select job_id, celery_task_id, platform, step, status, payload_json, result_json,
                       error_message, retry_count, input_token_count, output_token_count,
                       started_at, finished_at, updated_at
                from issue_detection_jobs
                where platform = %s
                order by started_at desc
                limit %s
                """,
                (platform, limit),
            )
            rows = cursor.fetchall()
    return [
        {
            "job_id": row[0],
            "celery_task_id": row[1],
            "platform": row[2],
            "step": row[3],
            "status": row[4],
            "payload": row[5] or {},
            "result": row[6],
            "error": row[7],
            "retry_count": int(row[8] or 0),
            "input_token_count": row[9],
            "output_token_count": row[10],
            "started_at": row[11],
            "finished_at": row[12],
            "updated_at": row[13],
        }
        for row in rows
    ]


def list_issue_merge_history(*, platform: str, assignment_version: str, limit: int = 50) -> list[dict[str, Any]]:
    safe_limit = max(1, min(limit, 200))
    with db_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                select
                    h.id,
                    h.survivor_issue_id,
                    survivor.name as survivor_issue_name,
                    survivor.status as survivor_issue_status,
                    h.source_issue_id,
                    source.name as source_issue_name,
                    source.status as source_issue_status,
                    h.decision,
                    h.merge_score,
                    h.shared_case_anchors,
                    h.conflict_reasons,
                    h.reason,
                    h.created_at
                from social_issue_merge_history h
                join social_issues survivor on survivor.id = h.survivor_issue_id
                join social_issues source on source.id = h.source_issue_id
                where exists (
                    select 1
                    from social_content_issue_assignments ass
                    join social_contents c on c.id = ass.social_content_id
                    where ass.issue_id = h.survivor_issue_id
                      and ass.assignment_version = %s
                      and ass.assignment_status = 'ASSIGNED'
                      and c.platform = %s
                )
                order by h.created_at desc, h.id desc
                limit %s
                """,
                (assignment_version, platform, safe_limit),
            )
            rows = cursor.fetchall()
    return [
        {
            "id": int(row[0]),
            "survivor_issue_id": int(row[1]),
            "survivor_issue_name": row[2],
            "survivor_issue_status": row[3],
            "source_issue_id": int(row[4]),
            "source_issue_name": row[5],
            "source_issue_status": row[6],
            "decision": row[7],
            "merge_score": float(row[8]) if row[8] is not None else None,
            "shared_case_anchors": row[9] or [],
            "conflict_reasons": row[10] or [],
            "reason": row[11],
            "created_at": row[12],
        }
        for row in rows
    ]


def get_issue_detection_candidate_diagnostics(
    *,
    platform: str,
    embedding_model: str,
    embedding_version: str,
    assignment_version: str,
    assignment_window_days: int,
    cluster_window_days: int,
) -> dict[str, int]:
    with db_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                select
                    count(*) filter (where c.platform = %s) as platform_content_count,
                    count(*) filter (
                        where c.platform = %s
                          and c.caption_clean is not null
                          and btrim(c.caption_clean) <> ''
                    ) as caption_clean_count,
                    count(distinct c.id) filter (
                        where c.platform = %s
                          and e.enrichment_status = 'DONE'
                          and e.should_enrich = true
                    ) as enriched_should_count,
                    count(distinct c.id) filter (
                        where c.platform = %s
                          and e.enrichment_status = 'DONE'
                          and e.should_enrich = true
                          and e.primary_topic is not null
                          and e.subtopic is not null
                    ) as enriched_with_topic_count,
                    count(distinct c.id) filter (
                        where c.platform = %s
                          and e.enrichment_status = 'DONE'
                          and e.should_enrich = true
                          and e.primary_topic is not null
                          and e.subtopic is not null
                          and coalesce(ass.assignment_status, 'PENDING') <> 'ASSIGNED'
                          and ass.issue_id is null
                    ) as unassigned_enriched_with_topic_count,
                    count(distinct c.id) filter (
                        where c.platform = %s
                          and e.enrichment_status = 'DONE'
                          and e.should_enrich = true
                          and e.primary_topic is not null
                          and e.subtopic is not null
                          and coalesce(ass.assignment_status, 'PENDING') <> 'ASSIGNED'
                          and ass.issue_id is null
                          and (
                            emb.id is null
                            or emb.embedding_status in ('PENDING', 'FAILED')
                            or (
                              emb.embedding_status = 'PROCESSING'
                              and emb.updated_at < now() - %s::interval
                            )
                          )
                    ) as embedding_candidate_count,
                    count(distinct c.id) filter (
                        where c.platform = %s
                          and emb.embedding_status = 'COMPLETED'
                          and emb.embedding is not null
                          and ass.assignment_status = 'PENDING'
                          and ass.issue_id is null
                    ) as assignment_candidate_count,
                    count(distinct c.id) filter (
                        where c.platform = %s
                          and emb.embedding_status = 'COMPLETED'
                          and emb.embedding is not null
                          and ass.assignment_status = 'PENDING'
                          and ass.issue_id is null
                          and coalesce(c.published_at, c.created_at) >= now() - %s::interval
                    ) as assignment_candidate_in_window_count,
                    count(distinct c.id) filter (
                        where c.platform = %s
                          and emb.embedding_status = 'COMPLETED'
                          and emb.embedding is not null
                          and ass.assignment_status = 'PENDING'
                          and ass.issue_id is null
                          and coalesce(c.published_at, c.created_at) >= now() - %s::interval
                    ) as cluster_candidate_count,
                    count(distinct c.id) filter (
                        where c.platform = %s
                          and emb.embedding_status = 'COMPLETED'
                          and emb.embedding is not null
                    ) as embedding_completed_count,
                    count(distinct c.id) filter (
                        where c.platform = %s
                          and emb.embedding_status = 'COMPLETED'
                          and emb.embedding is not null
                          and ass.id is null
                    ) as completed_embedding_missing_assignment_count,
                    count(distinct c.id) filter (
                        where c.platform = %s
                          and ass.assignment_status = 'PENDING'
                          and ass.issue_id is null
                    ) as assignment_pending_count,
                    count(distinct c.id) filter (
                        where c.platform = %s
                          and emb.embedding_status = 'PROCESSING'
                    ) as embedding_processing_count
                from social_contents c
                left join social_content_enrichments e on e.social_content_id = c.id
                left join social_content_embeddings emb
                  on emb.social_content_id = c.id
                 and emb.embedding_model = %s
                 and emb.embedding_version = %s
                left join social_content_issue_assignments ass
                  on ass.social_content_id = c.id
                 and ass.assignment_version = %s
                """,
                (
                    platform,
                    platform,
                    platform,
                    platform,
                    platform,
                    platform,
                    PROCESSING_STALE_INTERVAL,
                    platform,
                    platform,
                    f"{assignment_window_days} days",
                    platform,
                    f"{cluster_window_days} days",
                    platform,
                    platform,
                    platform,
                    platform,
                    embedding_model,
                    embedding_version,
                    assignment_version,
                ),
            )
            row = cursor.fetchone()
    return {
        "platform_content_count": int(row[0] or 0),
        "caption_clean_count": int(row[1] or 0),
        "enriched_should_count": int(row[2] or 0),
        "enriched_with_topic_count": int(row[3] or 0),
        "unassigned_enriched_with_topic_count": int(row[4] or 0),
        "embedding_candidate_count": int(row[5] or 0),
        "assignment_candidate_count": int(row[6] or 0),
        "assignment_candidate_in_window_count": int(row[7] or 0),
        "cluster_candidate_count": int(row[8] or 0),
        "embedding_completed_count": int(row[9] or 0),
        "completed_embedding_missing_assignment_count": int(row[10] or 0),
        "assignment_pending_count": int(row[11] or 0),
        "embedding_processing_count": int(row[12] or 0),
    }


def get_issue_detection_status_summary(
    *,
    platform: str,
    embedding_model: str,
    embedding_version: str,
    assignment_version: str,
) -> dict[str, int]:
    with db_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                select
                    count(distinct c.id) filter (
                        where e.enrichment_status = 'DONE'
                          and e.should_enrich = true
                          and e.primary_topic is not null
                          and e.subtopic is not null
                    ) as eligible_content_count,
                    count(distinct c.id) filter (
                        where ass.assignment_status = 'ASSIGNED'
                          and ass.issue_id is not null
                    ) as assigned_count,
                    count(distinct c.id) filter (
                        where ass.assignment_status = 'PENDING'
                          and ass.issue_id is null
                    ) as pending_count,
                    count(distinct c.id) filter (
                        where ass.assignment_status = 'LOW_CONFIDENCE'
                          and ass.issue_id is null
                    ) as low_confidence_count,
                    count(distinct c.id) filter (
                        where ass.assignment_status = 'FAILED'
                          and ass.issue_id is null
                    ) as failed_count,
                    count(distinct c.id) filter (
                        where emb.embedding_status = 'COMPLETED'
                          and emb.embedding is not null
                    ) as embedding_completed_count
                    ,
                    count(distinct c.id) filter (
                        where emb.embedding_status = 'PROCESSING'
                    ) as processing_count
                from social_contents c
                left join social_content_embeddings emb
                  on emb.social_content_id = c.id
                 and emb.embedding_model = %s
                 and emb.embedding_version = %s
                left join social_content_issue_assignments ass
                  on ass.social_content_id = c.id
                 and ass.assignment_version = %s
                left join social_content_enrichments e on e.social_content_id = c.id
                where c.platform = %s
                """,
                (embedding_model, embedding_version, assignment_version, platform),
            )
            row = cursor.fetchone()
    return {
        "eligible_content_count": int(row[0] or 0),
        "assigned_count": int(row[1] or 0),
        "pending_count": int(row[2] or 0),
        "low_confidence_count": int(row[3] or 0),
        "failed_count": int(row[4] or 0),
        "embedding_completed_count": int(row[5] or 0),
        "processing_count": int(row[6] or 0),
    }


def list_social_issues(
    *,
    platform: str,
    assignment_version: str,
    limit: int = 100,
    offset: int = 0,
    include_history: bool = False,
    sort: str = "recommended",
    status: str | None = None,
    rapid_growth: bool | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    primary_topic: str | None = None,
    search: str | None = None,
) -> list[dict[str, Any]]:
    safe_limit = max(1, min(limit, 500))
    safe_offset = max(0, offset)
    where_sql, where_params = _social_issue_list_where(
        platform=platform,
        assignment_version=assignment_version,
        include_history=include_history,
        status=status,
        rapid_growth=rapid_growth,
        date_from=date_from,
        date_to=date_to,
        primary_topic=primary_topic,
        search=search,
    )
    order_by = _issue_metrics_order_by(sort)
    with db_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                f"""
                select
                    si.id,
                    si.name,
                    si.issue_scope,
                    si.primary_topic,
                    si.subtopic,
                    si.status,
                    si.content_count,
                    si.first_seen_at,
                    si.last_seen_at,
                    si.prompt_version,
                    si.event_type,
                    si.main_entity,
                    si.related_entities,
                    si.location,
                    si.primary_location,
                    si.locations,
                    si.event_date,
                    si.event_start_date,
                    si.event_end_date,
                    si.canonical_event_summary,
                    si.member_count,
                    si.merged_into_issue_id,
                    si.created_at,
                    coalesce(m.growth_level, 'STABLE') as growth_level,
                    coalesce(m.growth_rate, 0) as growth_rate,
                    coalesce(m.absolute_growth, 0) as absolute_growth,
                    coalesce(m.current_window_count, 0) as current_window_count,
                    coalesce(m.previous_window_count, 0) as previous_window_count,
                    coalesce(m.priority_score, 0) as priority_score,
                    m.calculated_at as metrics_calculated_at,
                    m.growth_score,
                    m.volume_score,
                    m.engagement_score,
                    m.recency_score,
                    coalesce(m.current_window_engagement, 0) as current_window_engagement
                from social_issues si
                left join social_issue_metrics m
                  on m.issue_id = si.id
                 and m.platform = %s
                where {where_sql}
                order by {order_by}
                limit %s offset %s
                """,
                [platform, *where_params, safe_limit, safe_offset],
            )
            rows = cursor.fetchall()
    return [
        {
            "id": int(row[0]),
            "issue_name": row[1],
            "issue_scope": row[2],
            "primary_topic": row[3],
            "subtopic": row[4],
            "status": row[5],
            "content_count": int(row[6] or 0),
            "first_seen_at": row[7],
            "last_seen_at": row[8],
            "prompt_version": row[9],
            "event_type": row[10],
            "main_entity": row[11],
            "related_entities": row[12] or [],
            "location": row[13],
            "primary_location": row[14],
            "locations": row[15] or [],
            "event_date": row[16],
            "event_start_date": row[17],
            "event_end_date": row[18],
            "canonical_event_summary": row[19],
            "member_count": int(row[20] or row[6] or 0),
            "merged_into_issue_id": row[21],
            "created_at": row[22],
            "growth_level": row[23],
            "growth_rate": float(row[24] or 0),
            "absolute_growth": int(row[25] or 0),
            "current_window_count": int(row[26] or 0),
            "previous_window_count": int(row[27] or 0),
            "priority_score": float(row[28] or 0),
            "metrics_calculated_at": row[29],
            "growth_score": float(row[30]) if row[30] is not None else None,
            "volume_score": float(row[31]) if row[31] is not None else None,
            "engagement_score": float(row[32]) if row[32] is not None else None,
            "recency_score": float(row[33]) if row[33] is not None else None,
            "current_window_engagement": int(row[34] or 0),
        }
        for row in rows
    ]


def count_social_issues(
    *,
    platform: str,
    assignment_version: str,
    include_history: bool = False,
    status: str | None = None,
    rapid_growth: bool | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    primary_topic: str | None = None,
    search: str | None = None,
) -> int:
    where_sql, where_params = _social_issue_list_where(
        platform=platform,
        assignment_version=assignment_version,
        include_history=include_history,
        status=status,
        rapid_growth=rapid_growth,
        date_from=date_from,
        date_to=date_to,
        primary_topic=primary_topic,
        search=search,
    )
    with db_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                f"""
                select count(*)
                from social_issues si
                left join social_issue_metrics m
                  on m.issue_id = si.id
                 and m.platform = %s
                where {where_sql}
                """,
                [platform, *where_params],
            )
            row = cursor.fetchone()
    return int((row or (0,))[0] or 0)


def social_issue_total_pages(total_items: int, page_size: int) -> int:
    safe_page_size = max(1, min(page_size, 500))
    return ceil(total_items / safe_page_size) if total_items else 0


def _social_issue_list_where(
    *,
    platform: str,
    assignment_version: str,
    include_history: bool,
    status: str | None,
    rapid_growth: bool | None,
    date_from: date | None,
    date_to: date | None,
    primary_topic: str | None,
    search: str | None,
) -> tuple[str, list[Any]]:
    clauses: list[str] = []
    params: list[Any] = []
    normalized_status = str(status or "").strip().upper()
    if normalized_status:
        clauses.append("si.status = %s")
        params.append(normalized_status)
    elif include_history:
        clauses.append("si.status <> 'DELETED'")
    else:
        clauses.append("si.status not in ('MERGED', 'SPLIT', 'DELETED')")

    if rapid_growth is True:
        clauses.append("coalesce(m.growth_level, 'STABLE') = 'RAPID'")

    normalized_topic = str(primary_topic or "").strip()
    if normalized_topic:
        clauses.append("si.primary_topic = %s")
        params.append(normalized_topic)

    normalized_search = str(search or "").strip()
    if normalized_search:
        keyword = f"%{normalized_search}%"
        clauses.append(
            """
            (
                si.name ilike %s
                or si.canonical_event_summary ilike %s
                or si.primary_topic ilike %s
                or si.subtopic ilike %s
                or si.main_entity ilike %s
                or si.location ilike %s
                or si.primary_location ilike %s
                or si.related_entities::text ilike %s
                or si.locations::text ilike %s
            )
            """
        )
        params.extend([keyword, keyword, keyword, keyword, keyword, keyword, keyword, keyword, keyword])

    clauses.append(
        """
        (
            m.issue_id is not null
            or exists (
                select 1
                from social_content_issue_assignments ass
                join social_contents c
                  on c.id = ass.social_content_id
                 and c.platform = %s
                where ass.issue_id = si.id
                  and ass.assignment_version = %s
                  and ass.assignment_status = 'ASSIGNED'
            )
        )
        """
    )
    params.extend([platform, assignment_version])

    date_clauses = []
    date_params: list[Any] = []
    if date_from is not None:
        date_clauses.append("coalesce(c.published_at, c.created_at)::date >= %s")
        date_params.append(date_from)
    if date_to is not None:
        date_clauses.append("coalesce(c.published_at, c.created_at)::date <= %s")
        date_params.append(date_to)
    if date_clauses:
        clauses.append(
            f"""
            exists (
                select 1
                from social_content_issue_assignments ass
                join social_contents c
                  on c.id = ass.social_content_id
                 and c.platform = %s
                where ass.issue_id = si.id
                  and ass.assignment_version = %s
                  and ass.assignment_status = 'ASSIGNED'
                  and {" and ".join(date_clauses)}
            )
            """
        )
        params.extend([platform, assignment_version, *date_params])

    return " and ".join(f"({clause})" for clause in clauses), params


def _issue_metrics_order_by(sort: str) -> str:
    if sort == "fastest_growth":
        return (
            "coalesce(m.growth_rate, 0) desc, coalesce(m.absolute_growth, 0) desc, "
            "coalesce(m.current_window_count, 0) desc, si.last_seen_at desc, si.id desc"
        )
    if sort == "most_discussed":
        return (
            "coalesce(m.current_window_count, 0) desc, si.content_count desc, "
            "coalesce(m.priority_score, 0) desc, si.last_seen_at desc, si.id desc"
        )
    if sort == "most_engaged":
        return (
            "coalesce(m.current_window_engagement, 0) desc, coalesce(m.priority_score, 0) desc, "
            "si.last_seen_at desc, si.id desc"
        )
    if sort == "newest":
        return "si.created_at desc, si.id desc"
    return (
        "case "
        "when si.status = 'ACTIVE' and coalesce(m.growth_level, 'STABLE') = 'RAPID' then 1 "
        "when si.status = 'ACTIVE' then 2 "
        "when si.status = 'COOLING_DOWN' then 3 "
        "when si.status = 'CLOSED' then 4 "
        "else 5 end, "
        "coalesce(m.priority_score, 0) desc, si.last_seen_at desc, si.id desc"
    )


def list_issue_metric_source_rows(
    *,
    platform: str,
    assignment_version: str,
    window_hours: int,
    now: datetime | None = None,
) -> list[dict[str, Any]]:
    resolved_now = now or datetime.now(UTC)
    if resolved_now.tzinfo is None:
        resolved_now = resolved_now.replace(tzinfo=UTC)
    window = timedelta(hours=max(1, int(window_hours)))
    current_start = resolved_now - window
    previous_start = resolved_now - (window * 2)

    with db_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                with issue_content as (
                    select
                        ass.issue_id,
                        coalesce(c.published_at::timestamptz, c.created_at::timestamptz) as observed_at,
                        (
                            coalesce(c.like_count, 0)
                          + coalesce(c.comment_count, 0)
                          + coalesce(c.share_count, 0)
                          + coalesce(c.view_count, 0)
                          + coalesce(c.repost_count, 0)
                        )::bigint as engagement_value
                    from social_content_issue_assignments ass
                    join social_contents c
                      on c.id = ass.social_content_id
                     and c.platform = %s
                    join social_issues si
                      on si.id = ass.issue_id
                     and si.status <> 'DELETED'
                    where ass.assignment_version = %s
                      and ass.assignment_status = 'ASSIGNED'
                      and ass.issue_id is not null
                ),
                scoped_issue_content as (
                    select *
                    from issue_content
                    where observed_at >= %s::timestamptz
                      and observed_at < %s::timestamptz
                )
                select
                    si.id,
                    si.status,
                    si.content_count,
                    si.last_seen_at,
                    si.created_at,
                    count(sc.issue_id) filter (
                        where sc.observed_at >= %s::timestamptz
                          and sc.observed_at < %s::timestamptz
                    )::integer as current_window_count,
                    count(sc.issue_id) filter (
                        where sc.observed_at >= %s::timestamptz
                          and sc.observed_at < %s::timestamptz
                    )::integer as previous_window_count,
                    coalesce(sum(sc.engagement_value) filter (
                        where sc.observed_at >= %s::timestamptz
                          and sc.observed_at < %s::timestamptz
                    ), 0)::bigint as current_window_engagement,
                    max(sc.observed_at) as latest_observed_at
                from social_issues si
                join (
                    select distinct ass.issue_id
                    from social_content_issue_assignments ass
                    join social_contents c
                      on c.id = ass.social_content_id
                     and c.platform = %s
                    where ass.assignment_version = %s
                      and ass.assignment_status = 'ASSIGNED'
                      and ass.issue_id is not null
                ) platform_issues on platform_issues.issue_id = si.id
                left join scoped_issue_content sc on sc.issue_id = si.id
                where si.status <> 'DELETED'
                group by si.id, si.status, si.content_count, si.last_seen_at, si.created_at
                order by si.id
                """,
                (
                    platform,
                    assignment_version,
                    previous_start,
                    resolved_now,
                    current_start,
                    resolved_now,
                    previous_start,
                    current_start,
                    current_start,
                    resolved_now,
                    platform,
                    assignment_version,
                ),
            )
            rows = cursor.fetchall()

    return [
        {
            "id": int(row[0]),
            "status": row[1],
            "content_count": int(row[2] or 0),
            "last_seen_at": row[3],
            "created_at": row[4],
            "current_window_count": int(row[5] or 0),
            "previous_window_count": int(row[6] or 0),
            "current_window_engagement": int(row[7] or 0),
            "latest_observed_at": row[8],
            "metrics_calculated_at": resolved_now,
        }
        for row in rows
    ]


def upsert_issue_metrics(*, platform: str, metrics: list[dict[str, Any]]) -> int:
    if not metrics:
        return 0
    with db_connection() as connection:
        with connection.cursor() as cursor:
            cursor.executemany(
                """
                insert into social_issue_metrics (
                    issue_id, platform, current_window_count, previous_window_count,
                    absolute_growth, growth_rate, growth_level, growth_score,
                    volume_score, engagement_score, recency_score,
                    current_window_engagement, priority_score, calculated_at,
                    created_at, updated_at
                ) values (
                    %(issue_id)s, %(platform)s, %(current_window_count)s, %(previous_window_count)s,
                    %(absolute_growth)s, %(growth_rate)s, %(growth_level)s, %(growth_score)s,
                    %(volume_score)s, %(engagement_score)s, %(recency_score)s,
                    %(current_window_engagement)s, %(priority_score)s, %(calculated_at)s,
                    now(), now()
                )
                on conflict (issue_id, platform) do update
                set current_window_count = excluded.current_window_count,
                    previous_window_count = excluded.previous_window_count,
                    absolute_growth = excluded.absolute_growth,
                    growth_rate = excluded.growth_rate,
                    growth_level = excluded.growth_level,
                    growth_score = excluded.growth_score,
                    volume_score = excluded.volume_score,
                    engagement_score = excluded.engagement_score,
                    recency_score = excluded.recency_score,
                    current_window_engagement = excluded.current_window_engagement,
                    priority_score = excluded.priority_score,
                    calculated_at = excluded.calculated_at,
                    updated_at = now()
                """,
                [
                    {
                        **item,
                        "platform": platform,
                    }
                    for item in metrics
                ],
            )
            affected = int(cursor.rowcount or 0)
        connection.commit()
    return affected


def get_social_issue_detail(*, issue_id: int, platform: str, assignment_version: str) -> dict[str, Any]:
    with db_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                select
                    si.id,
                    si.name,
                    si.issue_scope,
                    si.primary_topic,
                    si.subtopic,
                    si.status,
                    count(distinct ass.social_content_id) as content_count,
                    si.first_seen_at,
                    si.last_seen_at,
                    si.prompt_version,
                    si.event_type,
                    si.main_entity,
                    si.related_entities,
                    si.location,
                    si.primary_location,
                    si.locations,
                    si.event_date,
                    si.event_start_date,
                    si.event_end_date,
                    si.canonical_event_summary,
                    si.member_count,
                    si.merged_into_issue_id,
                    coalesce(m.growth_level, 'STABLE') as growth_level,
                    coalesce(m.growth_rate, 0) as growth_rate,
                    coalesce(m.absolute_growth, 0) as absolute_growth,
                    coalesce(m.current_window_count, 0) as current_window_count,
                    coalesce(m.previous_window_count, 0) as previous_window_count,
                    coalesce(m.priority_score, 0) as priority_score,
                    m.calculated_at as metrics_calculated_at,
                    m.growth_score,
                    m.volume_score,
                    m.engagement_score,
                    m.recency_score,
                    coalesce(m.current_window_engagement, 0) as current_window_engagement
                from social_issues si
                join social_content_issue_assignments ass
                  on ass.issue_id = si.id
                 and ass.assignment_version = %s
                 and ass.assignment_status = 'ASSIGNED'
                join social_contents c
                  on c.id = ass.social_content_id
                 and c.platform = %s
                left join social_issue_metrics m
                  on m.issue_id = si.id
                 and m.platform = %s
                where si.id = %s
                  and si.status <> 'DELETED'
                group by
                    si.id, si.name, si.issue_scope, si.primary_topic, si.subtopic,
                    si.status, si.first_seen_at, si.last_seen_at, si.prompt_version,
                    si.event_type, si.main_entity, si.related_entities, si.location,
                    si.primary_location, si.locations, si.event_date, si.event_start_date,
                    si.event_end_date, si.canonical_event_summary, si.member_count,
                    si.merged_into_issue_id, m.growth_level, m.growth_rate,
                    m.absolute_growth, m.current_window_count, m.previous_window_count,
                    m.priority_score, m.calculated_at, m.growth_score, m.volume_score,
                    m.engagement_score, m.recency_score, m.current_window_engagement
                """,
                (assignment_version, platform, platform, issue_id),
            )
            issue_row = cursor.fetchone()
            if issue_row is None:
                raise SocialIssueNotFoundError("Issue tidak ditemukan untuk platform ini.")

            cursor.execute(
                """
                select
                    c.id,
                    c.author_username,
                    coalesce(nullif(btrim(c.caption), ''), c.caption_clean),
                    c.published_at,
                    c.content_url,
                    c.content_type,
                    c.media_type,
                    c.media_url,
                    ass.assignment_status,
                    ass.assigned_at,
                    ass.similarity,
                    ass.similarity_source,
                    ass.event_consistency_status,
                    ass.event_consistency_reasons,
                    ass.cluster_id,
                    ass.cluster_probability,
                    ass.cluster_outlier_score,
                    emb.embedding,
                    e.primary_topic,
                    e.subtopic,
                    e.main_entity,
                    e.main_event,
                    e.location,
                    e.event_date,
                    ass.similarity,
                    ass.event_consistency_status,
                    ass.relation_type
                from social_content_issue_assignments ass
                join social_contents c
                  on c.id = ass.social_content_id
                 and c.platform = %s
                join social_content_embeddings emb
                  on emb.social_content_id = c.id
                 and emb.embedding_model = %s
                 and emb.embedding_version = %s
                 and emb.embedding_status = 'COMPLETED'
                 and emb.embedding is not null
                left join lateral (
                    select e.primary_topic, e.subtopic, e.main_entity, e.main_event, e.location, e.event_date, e.id
                    from social_content_enrichments e
                    where e.social_content_id = c.id
                    order by e.processed_at desc nulls last, e.id desc
                    limit 1
                ) e on true
                where ass.issue_id = %s
                  and ass.assignment_version = %s
                  and ass.assignment_status = 'ASSIGNED'
                order by ass.assigned_at desc nulls last, c.published_at desc nulls last, c.id desc
                """,
                (
                    platform,
                    settings.issue_detection_embedding_model,
                    settings.issue_detection_embedding_version,
                    issue_id,
                    assignment_version,
                ),
            )
            content_rows = cursor.fetchall()

    return {
        "id": int(issue_row[0]),
        "issue_name": issue_row[1],
        "issue_scope": issue_row[2],
        "primary_topic": issue_row[3],
        "subtopic": issue_row[4],
        "status": issue_row[5],
        "content_count": int(issue_row[6] or 0),
        "first_seen_at": issue_row[7],
        "last_seen_at": issue_row[8],
        "prompt_version": issue_row[9],
        "event_type": issue_row[10],
        "main_entity": issue_row[11],
        "related_entities": issue_row[12] or [],
        "location": issue_row[13],
        "primary_location": issue_row[14],
        "locations": issue_row[15] or [],
        "event_date": issue_row[16],
        "event_start_date": issue_row[17],
        "event_end_date": issue_row[18],
        "canonical_event_summary": issue_row[19],
        "member_count": int(issue_row[20] or issue_row[6] or 0),
        "merged_into_issue_id": issue_row[21],
        "growth_level": issue_row[22],
        "growth_rate": float(issue_row[23] or 0),
        "absolute_growth": int(issue_row[24] or 0),
        "current_window_count": int(issue_row[25] or 0),
        "previous_window_count": int(issue_row[26] or 0),
        "priority_score": float(issue_row[27] or 0),
        "metrics_calculated_at": issue_row[28],
        "growth_score": float(issue_row[29]) if issue_row[29] is not None else None,
        "volume_score": float(issue_row[30]) if issue_row[30] is not None else None,
        "engagement_score": float(issue_row[31]) if issue_row[31] is not None else None,
        "recency_score": float(issue_row[32]) if issue_row[32] is not None else None,
        "current_window_engagement": int(issue_row[33] or 0),
        "contents": [
            {
                "content_id": int(row[0]),
                "author_username": row[1],
                "caption": row[2],
                "published_at": row[3],
                "content_url": row[4],
                "content_type": row[5],
                "media_type": row[6],
                "media_url": row[7],
                "issue_assignment_status": row[8],
                "assigned_at": row[9],
                "similarity": float(row[10]) if row[10] is not None else None,
                "similarity_source": row[11],
                "event_consistency_status": row[12],
                "event_consistency_reasons": row[13] or [],
                "cluster_id": row[14],
                "cluster_probability": float(row[15]) if row[15] is not None else None,
                "cluster_outlier_score": float(row[16]) if row[16] is not None else None,
                "embedding": list(row[17]),
                "primary_topic": row[18],
                "subtopic": row[19],
                "main_entity": row[20],
                "main_event": row[21],
                "location": row[22],
                "event_date": row[23],
            }
            for row in content_rows
        ],
    }


def delete_social_issue(*, issue_id: int, platform: str, assignment_version: str) -> dict[str, Any]:
    with db_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                select si.id
                from social_issues si
                join social_content_issue_assignments ass
                  on ass.issue_id = si.id
                 and ass.assignment_version = %s
                 and ass.assignment_status = 'ASSIGNED'
                join social_contents c
                  on c.id = ass.social_content_id
                 and c.platform = %s
                where si.id = %s
                  and si.status <> 'DELETED'
                limit 1
                """,
                (assignment_version, platform, issue_id),
            )
            if cursor.fetchone() is None:
                raise SocialIssueNotFoundError("Issue tidak ditemukan untuk platform ini.")

            cursor.execute(
                """
                update social_content_issue_assignments ass
                set assignment_status = 'PENDING',
                    issue_id = null,
                    similarity = null,
                    similarity_source = null,
                    event_consistency_status = null,
                    event_consistency_reasons = '[]'::jsonb,
                    relation_type = null,
                    shared_case_anchors = '[]'::jsonb,
                    assignment_reason = 'Issue deleted by user',
                    assigned_at = null,
                    updated_at = now()
                from social_contents c
                where ass.issue_id = %s
                  and ass.assignment_version = %s
                  and ass.assignment_status = 'ASSIGNED'
                  and c.id = ass.social_content_id
                  and c.platform = %s
                """,
                (issue_id, assignment_version, platform),
            )
            released_content_count = int(cursor.rowcount or 0)

            cursor.execute(
                """
                update social_issues
                set status = 'DELETED',
                    content_count = 0,
                    member_count = 0,
                    updated_at = now()
                where id = %s
                """,
                (issue_id,),
            )
        connection.commit()
    return {
        "issue_id": issue_id,
        "status": "DELETED",
        "released_content_count": released_content_count,
    }


def claim_embedding_candidates(
    *,
    platform: str,
    limit: int,
    embedding_model: str,
    embedding_version: str,
    assignment_version: str,
    force_reprocess: bool = False,
) -> list[dict[str, Any]]:
    status_clause = (
        "true"
        if force_reprocess
        else """
        (
            emb.id is null
            or emb.embedding_status in ('PENDING', 'FAILED')
            or (
                emb.embedding_status = 'PROCESSING'
                and emb.updated_at < now() - %s::interval
            )
        )
        and (
            ass.id is null
            or ass.assignment_status in ('PENDING', 'FAILED')
        )
        and ass.issue_id is null
        """
    )
    params: list[Any] = []
    if not force_reprocess:
        params.append(PROCESSING_STALE_INTERVAL)
    params.extend([platform, limit])
    now = datetime.now(UTC)

    with db_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                f"""
                with candidates as (
                    select c.id
                    from social_contents c
                    left join social_content_embeddings emb
                      on emb.social_content_id = c.id
                     and emb.embedding_model = %s
                     and emb.embedding_version = %s
                    left join social_content_issue_assignments ass
                      on ass.social_content_id = c.id
                     and ass.assignment_version = %s
                    join lateral (
                        select e.primary_topic, e.subtopic
                        from social_content_enrichments e
                        where e.social_content_id = c.id
                          and e.enrichment_status = 'DONE'
                          and e.should_enrich = true
                          and e.primary_topic is not null
                          and e.subtopic is not null
                        order by e.processed_at desc nulls last, e.id desc
                        limit 1
                    ) e on true
                    where {status_clause}
                      and c.platform = %s
                      and c.caption_clean is not null
                      and btrim(c.caption_clean) <> ''
                    order by coalesce(c.published_at, c.created_at) desc, c.id desc
                    limit %s
                    for update of c skip locked
                ),
                claimed as (
                    insert into social_content_embeddings (
                        social_content_id, embedding_status, embedding_model, embedding_version,
                        error_message, created_at, updated_at
                    )
                    select id, 'PROCESSING', %s, %s, null, %s, %s
                    from candidates
                    on conflict (social_content_id, embedding_model, embedding_version) do update
                    set embedding_status = 'PROCESSING',
                        error_message = null,
                        updated_at = excluded.updated_at
                    returning social_content_id
                ),
                assignment_claims as (
                    insert into social_content_issue_assignments (
                        social_content_id, assignment_version, assignment_status,
                        created_at, updated_at
                    )
                    select id, %s, 'PENDING', %s, %s
                    from candidates
                    on conflict (social_content_id, assignment_version) do update
                    set updated_at = excluded.updated_at
                    returning social_content_id
                )
                select c.id, c.caption_clean, e.primary_topic, e.subtopic
                from candidates
                join social_contents c on c.id = candidates.id
                join lateral (
                    select e.primary_topic, e.subtopic
                    from social_content_enrichments e
                    where e.social_content_id = candidates.id
                      and e.enrichment_status = 'DONE'
                      and e.should_enrich = true
                    order by e.processed_at desc nulls last, e.id desc
                    limit 1
                ) e on true
                order by coalesce(c.published_at, c.created_at) desc, c.id desc
                """,
                (
                    embedding_model,
                    embedding_version,
                    assignment_version,
                    *params,
                    embedding_model,
                    embedding_version,
                    now,
                    now,
                    assignment_version,
                    now,
                    now,
                ),
            )
            rows = cursor.fetchall()
        connection.commit()

    return [
        {
            "id": int(row[0]),
            "caption_clean": str(row[1]),
            "primary_topic": row[2],
            "subtopic": row[3],
        }
        for row in rows
    ]


def save_content_embeddings(
    *,
    embeddings: list[dict[str, Any]],
    embedding_model: str,
    embedding_version: str,
    assignment_version: str,
    force_reprocess: bool = False,
) -> None:
    if not embeddings:
        return
    now = datetime.now(UTC)
    with db_connection() as connection:
        with connection.cursor() as cursor:
            cursor.executemany(
                """
                insert into social_content_embeddings (
                    social_content_id, embedding_status, embedding_model, embedding_version,
                    embedding, error_message, processed_at, created_at, updated_at
                ) values (
                    %s, 'COMPLETED', %s, %s,
                    %s, null, %s, %s, %s
                )
                on conflict (social_content_id, embedding_model, embedding_version) do update
                set embedding_status = 'COMPLETED',
                    embedding = excluded.embedding,
                    error_message = null,
                    processed_at = excluded.processed_at,
                    updated_at = excluded.updated_at
                """,
                [
                    (
                        int(item["id"]),
                        embedding_model,
                        embedding_version,
                        item["embedding"],
                        now,
                        now,
                        now,
                    )
                    for item in embeddings
                ],
            )
            cursor.executemany(
                """
                insert into social_content_issue_assignments (
                    social_content_id, assignment_version, assignment_status,
                    created_at, updated_at
                ) values (
                    %s, %s, 'PENDING',
                    %s, %s
                )
                on conflict (social_content_id, assignment_version) do update
                set assignment_status = case
                        when %s then 'PENDING'
                        else social_content_issue_assignments.assignment_status
                    end,
                    issue_id = case
                        when %s then null
                        else social_content_issue_assignments.issue_id
                    end,
                    similarity = case
                        when %s then null
                        else social_content_issue_assignments.similarity
                    end,
                    cluster_id = case
                        when %s then null
                        else social_content_issue_assignments.cluster_id
                    end,
                    assigned_at = case
                        when %s then null
                        else social_content_issue_assignments.assigned_at
                    end,
                    updated_at = excluded.updated_at
                where %s
                   or (
                       social_content_issue_assignments.issue_id is null
                       and social_content_issue_assignments.assignment_status <> 'ASSIGNED'
                   )
                """,
                [
                    (
                        int(item["id"]),
                        assignment_version,
                        now,
                        now,
                        force_reprocess,
                        force_reprocess,
                        force_reprocess,
                        force_reprocess,
                        force_reprocess,
                        force_reprocess,
                    )
                    for item in embeddings
                ],
            )
        connection.commit()


def mark_embedding_failed(
    *,
    content_ids: list[int],
    embedding_model: str,
    embedding_version: str,
) -> None:
    if not content_ids:
        return
    with db_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                update social_content_embeddings
                set embedding_status = 'FAILED',
                    updated_at = now()
                where social_content_id = any(%s)
                  and embedding_model = %s
                  and embedding_version = %s
                """,
                (content_ids, embedding_model, embedding_version),
            )
        connection.commit()


def list_assignment_candidates(
    *,
    platform: str,
    embedding_model: str,
    embedding_version: str,
    assignment_version: str,
    limit: int,
    window_days: int,
    force_reprocess: bool = False,
) -> list[dict[str, Any]]:
    _ensure_pending_assignments_for_completed_embeddings(
        platform=platform,
        embedding_model=embedding_model,
        embedding_version=embedding_version,
        assignment_version=assignment_version,
    )
    assignment_clause = "true" if force_reprocess else "ass.assignment_status = 'PENDING' and ass.issue_id is null"
    with db_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                f"""
                select
                    c.id,
                    emb.embedding,
                    e.primary_topic,
                    e.subtopic,
                    c.published_at,
                    c.caption_clean,
                    e.main_entity,
                    e.main_event,
                    e.location,
                    e.event_date
                from social_contents c
                join social_content_embeddings emb on emb.social_content_id = c.id
                join social_content_issue_assignments ass
                  on ass.social_content_id = c.id
                 and ass.assignment_version = %s
                join lateral (
                    select e.primary_topic, e.subtopic, e.main_entity, e.main_event, e.location, e.event_date
                    from social_content_enrichments e
                    where e.social_content_id = c.id
                      and e.enrichment_status = 'DONE'
                      and e.should_enrich = true
                      and e.primary_topic is not null
                      and e.subtopic is not null
                    order by e.processed_at desc nulls last, e.id desc
                    limit 1
                ) e on true
                where c.platform = %s
                  and emb.embedding_model = %s
                  and emb.embedding_version = %s
                  and emb.embedding_status = 'COMPLETED'
                  and emb.embedding is not null
                  and {assignment_clause}
                  and coalesce(c.published_at, c.created_at) >= now() - %s::interval
                order by coalesce(c.published_at, c.created_at) desc, c.id desc
                limit %s
                """,
                (assignment_version, platform, embedding_model, embedding_version, f"{window_days} days", limit),
            )
            rows = cursor.fetchall()

    return [
        {
            "id": int(row[0]),
            "embedding": list(row[1]),
            "primary_topic": row[2],
            "subtopic": row[3],
            "published_at": row[4],
            "caption_clean": row[5],
            "main_entity": row[6],
            "main_event": row[7],
            "location": row[8],
            "event_date": row[9],
        }
        for row in rows
    ]


def list_active_issues(
    *,
    primary_topic: str | None,
    window_days: int,
    platform: str | None = None,
    assignment_version: str | None = None,
    limit: int | None = None,
) -> list[dict[str, Any]]:
    filters = [
        "status in ('ACTIVE', 'COOLING_DOWN')",
        "last_seen_at >= now() - %s::interval",
        "centroid_embedding is not null",
    ]
    params: list[Any] = [f"{window_days} days"]
    if primary_topic is not None:
        filters.append("primary_topic = %s")
        params.append(primary_topic)
    if platform is not None and assignment_version is not None:
        filters.append(
            """
            exists (
                select 1
                from social_content_issue_assignments ass
                join social_contents c on c.id = ass.social_content_id
                where ass.issue_id = social_issues.id
                  and ass.assignment_version = %s
                  and ass.assignment_status = 'ASSIGNED'
                  and c.platform = %s
            )
            """
        )
        params.extend([assignment_version, platform])
    order_sql = "last_seen_at desc, id desc"
    if limit is not None:
        params.append(max(1, min(int(limit), 1000)))
    with db_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                f"""
                select
                    id,
                    centroid_embedding,
                    canonical_embedding,
                    content_count,
                    member_count,
                    name,
                    issue_scope,
                    primary_topic,
                    subtopic,
                    event_type,
                    main_entity,
                    related_entities,
                    location,
                    primary_location,
                    locations,
                    event_date,
                    event_start_date,
                    event_end_date,
                    canonical_event_summary
                from social_issues
                where {" and ".join(filters)}
                order by {order_sql}
                {f"limit %s" if limit is not None else ""}
                """,
                tuple(params),
            )
            rows = cursor.fetchall()
    return [
        {
            "id": int(row[0]),
            "centroid_embedding": list(row[1]),
            "canonical_embedding": list(row[2]) if row[2] is not None else list(row[1]),
            "content_count": int(row[3] or 0),
            "member_count": int(row[4] or row[3] or 0),
            "issue_name": row[5],
            "issue_scope": row[6],
            "primary_topic": row[7],
            "subtopic": row[8],
            "event_type": row[9],
            "main_entity": row[10],
            "related_entities": row[11] or [],
            "location": row[12],
            "primary_location": row[13],
            "locations": row[14] or [],
            "event_date": row[15],
            "event_start_date": row[16],
            "event_end_date": row[17],
            "canonical_event_summary": row[18],
        }
        for row in rows
    ]


def list_recent_closed_issues(*, primary_topic: str, window_days: int) -> list[dict[str, Any]]:
    with db_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                select
                    id,
                    centroid_embedding,
                    canonical_embedding,
                    content_count,
                    member_count,
                    name,
                    issue_scope,
                    primary_topic,
                    subtopic,
                    event_type,
                    main_entity,
                    related_entities,
                    location,
                    primary_location,
                    locations,
                    event_date,
                    event_start_date,
                    event_end_date,
                    canonical_event_summary
                from social_issues
                where primary_topic = %s
                  and status = 'CLOSED'
                  and last_seen_at >= now() - %s::interval
                  and centroid_embedding is not null
                order by last_seen_at desc, id desc
                """,
                (primary_topic, f"{window_days} days"),
            )
            rows = cursor.fetchall()
    return [
        {
            "id": int(row[0]),
            "centroid_embedding": list(row[1]),
            "canonical_embedding": list(row[2]) if row[2] is not None else list(row[1]),
            "content_count": int(row[3] or 0),
            "member_count": int(row[4] or row[3] or 0),
            "issue_name": row[5],
            "issue_scope": row[6],
            "primary_topic": row[7],
            "subtopic": row[8],
            "event_type": row[9],
            "main_entity": row[10],
            "related_entities": row[11] or [],
            "location": row[12],
            "primary_location": row[13],
            "locations": row[14] or [],
            "event_date": row[15],
            "event_start_date": row[16],
            "event_end_date": row[17],
            "canonical_event_summary": row[18],
        }
        for row in rows
    ]


def list_merge_candidate_issues(*, window_days: int, limit: int = 200) -> list[dict[str, Any]]:
    with db_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                select
                    id,
                    centroid_embedding,
                    canonical_embedding,
                    content_count,
                    member_count,
                    name,
                    issue_scope,
                    primary_topic,
                    subtopic,
                    event_type,
                    main_entity,
                    related_entities,
                    primary_location,
                    locations,
                    event_date,
                    event_start_date,
                    event_end_date,
                    canonical_event_summary,
                    first_seen_at,
                    last_seen_at
                from social_issues
                where status in ('ACTIVE', 'COOLING_DOWN')
                  and last_seen_at >= now() - %s::interval
                  and centroid_embedding is not null
                order by primary_topic asc, subtopic asc nulls last, last_seen_at desc, id desc
                limit %s
                """,
                (f"{window_days} days", limit),
            )
            rows = cursor.fetchall()
    return [
        {
            "id": int(row[0]),
            "centroid_embedding": list(row[1]),
            "canonical_embedding": list(row[2]) if row[2] is not None else list(row[1]),
            "content_count": int(row[3] or 0),
            "member_count": int(row[4] or row[3] or 0),
            "issue_name": row[5],
            "issue_scope": row[6],
            "primary_topic": row[7],
            "subtopic": row[8],
            "event_type": row[9],
            "main_entity": row[10],
            "related_entities": row[11] or [],
            "primary_location": row[12],
            "locations": row[13] or [],
            "event_date": row[14],
            "event_start_date": row[15],
            "event_end_date": row[16],
            "canonical_event_summary": row[17],
            "first_seen_at": row[18],
            "last_seen_at": row[19],
        }
        for row in rows
    ]


def list_issue_merge_backfill_candidates(
    *,
    platform: str,
    assignment_version: str,
    lookback_days: int,
    include_recent_closed: bool,
    limit: int = 1000,
) -> list[dict[str, Any]]:
    safe_limit = max(2, min(limit, 5000))
    with db_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                select
                    si.id,
                    si.centroid_embedding,
                    si.canonical_embedding,
                    si.content_count,
                    si.member_count,
                    si.name,
                    si.issue_scope,
                    si.primary_topic,
                    si.subtopic,
                    si.event_type,
                    si.main_entity,
                    si.related_entities,
                    si.location,
                    si.primary_location,
                    si.locations,
                    si.event_date,
                    si.event_start_date,
                    si.event_end_date,
                    si.canonical_event_summary,
                    si.first_seen_at,
                    si.last_seen_at,
                    si.status
                from social_issues si
                where si.centroid_embedding is not null
                  and (
                    (
                      si.status in ('ACTIVE', 'COOLING_DOWN')
                      and si.last_seen_at >= now() - %s::interval
                    )
                    or (
                      %s
                      and si.status = 'CLOSED'
                      and si.last_seen_at >= now() - %s::interval
                    )
                  )
                  and exists (
                    select 1
                    from social_content_issue_assignments ass
                    join social_contents c
                      on c.id = ass.social_content_id
                     and c.platform = %s
                    where ass.issue_id = si.id
                      and ass.assignment_version = %s
                      and ass.assignment_status = 'ASSIGNED'
                  )
                order by si.primary_topic asc, si.subtopic asc nulls last, si.last_seen_at desc, si.id desc
                limit %s
                """,
                (
                    f"{lookback_days} days",
                    include_recent_closed,
                    f"{lookback_days} days",
                    platform,
                    assignment_version,
                    safe_limit,
                ),
            )
            rows = cursor.fetchall()
    return [
        {
            "id": int(row[0]),
            "centroid_embedding": list(row[1]),
            "canonical_embedding": list(row[2]) if row[2] is not None else list(row[1]),
            "content_count": int(row[3] or 0),
            "member_count": int(row[4] or row[3] or 0),
            "issue_name": row[5],
            "issue_scope": row[6],
            "primary_topic": row[7],
            "subtopic": row[8],
            "event_type": row[9],
            "main_entity": row[10],
            "related_entities": row[11] or [],
            "location": row[12],
            "primary_location": row[13],
            "locations": row[14] or [],
            "event_date": row[15],
            "event_start_date": row[16],
            "event_end_date": row[17],
            "canonical_event_summary": row[18],
            "first_seen_at": row[19],
            "last_seen_at": row[20],
            "status": row[21],
        }
        for row in rows
    ]


def list_issues_by_ids(*, issue_ids: list[int] | set[int] | tuple[int, ...]) -> list[dict[str, Any]]:
    normalized_ids = sorted({int(issue_id) for issue_id in issue_ids if issue_id is not None})
    if not normalized_ids:
        return []
    with db_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                select
                    id,
                    centroid_embedding,
                    canonical_embedding,
                    content_count,
                    member_count,
                    name,
                    issue_scope,
                    primary_topic,
                    subtopic,
                    event_type,
                    main_entity,
                    related_entities,
                    location,
                    primary_location,
                    locations,
                    event_date,
                    event_start_date,
                    event_end_date,
                    canonical_event_summary,
                    first_seen_at,
                    last_seen_at,
                    status
                from social_issues
                where id = any(%s)
                  and status in ('ACTIVE', 'COOLING_DOWN')
                  and centroid_embedding is not null
                order by primary_topic asc, subtopic asc nulls last, last_seen_at desc, id desc
                """,
                (normalized_ids,),
            )
            rows = cursor.fetchall()
    return [
        {
            "id": int(row[0]),
            "centroid_embedding": list(row[1]),
            "canonical_embedding": list(row[2]) if row[2] is not None else list(row[1]),
            "content_count": int(row[3] or 0),
            "member_count": int(row[4] or row[3] or 0),
            "issue_name": row[5],
            "issue_scope": row[6],
            "primary_topic": row[7],
            "subtopic": row[8],
            "event_type": row[9],
            "main_entity": row[10],
            "related_entities": row[11] or [],
            "location": row[12],
            "primary_location": row[13],
            "locations": row[14] or [],
            "event_date": row[15],
            "event_start_date": row[16],
            "event_end_date": row[17],
            "canonical_event_summary": row[18],
            "first_seen_at": row[19],
            "last_seen_at": row[20],
            "status": row[21],
        }
        for row in rows
    ]


def merge_issues(
    *,
    survivor_issue_id: int,
    source_issue_id: int,
    assignment_version: str,
    merge_score: float,
    shared_case_anchors: list[str],
    conflict_reasons: list[str],
    reason: str,
) -> None:
    if survivor_issue_id == source_issue_id:
        return
    with db_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                update social_content_issue_assignments
                set issue_id = %s,
                    updated_at = now()
                where issue_id = %s
                  and assignment_version = %s
                  and assignment_status = 'ASSIGNED'
                """,
                (survivor_issue_id, source_issue_id, assignment_version),
            )
            cursor.execute(
                """
                update social_issues
                set status = 'MERGED',
                    merged_into_issue_id = %s,
                    updated_at = now()
                where id = %s
                """,
                (survivor_issue_id, source_issue_id),
            )
            cursor.execute(
                """
                insert into social_issue_merge_history (
                    survivor_issue_id, source_issue_id, decision, merge_score,
                    shared_case_anchors, conflict_reasons, reason
                ) values (
                    %s, %s, 'AUTO_MERGE', %s,
                    %s::jsonb, %s::jsonb, %s
                )
                """,
                (
                    survivor_issue_id,
                    source_issue_id,
                    merge_score,
                    json.dumps(shared_case_anchors),
                    json.dumps(conflict_reasons),
                    reason,
                ),
            )
            _refresh_issue_metadata_in_cursor(
                cursor,
                issue_id=survivor_issue_id,
                assignment_version=assignment_version,
                canonical_embedding=None,
            )
        connection.commit()


def reopen_closed_issue(*, issue_id: int, reason: str) -> None:
    del reason
    with db_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                update social_issues
                set status = 'ACTIVE',
                    updated_at = now()
                where id = %s
                  and status = 'CLOSED'
                """,
                (issue_id,),
            )
        connection.commit()


def record_issue_merge_decision(
    *,
    left_issue_id: int,
    right_issue_id: int,
    decision: str,
    merge_score: float,
    shared_case_anchors: list[str],
    conflict_reasons: list[str],
    reason: str,
) -> None:
    survivor_issue_id = min(left_issue_id, right_issue_id)
    source_issue_id = max(left_issue_id, right_issue_id)
    with db_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                insert into social_issue_merge_history (
                    survivor_issue_id, source_issue_id, decision, merge_score,
                    shared_case_anchors, conflict_reasons, reason
                ) values (
                    %s, %s, %s, %s,
                    %s::jsonb, %s::jsonb, %s
                )
                """,
                (
                    survivor_issue_id,
                    source_issue_id,
                    decision,
                    merge_score,
                    json.dumps(shared_case_anchors),
                    json.dumps(conflict_reasons),
                    reason,
                ),
            )
        connection.commit()


def record_cluster_assignment_decision(
    *,
    cluster_run_id: UUID | None,
    cluster_id: str,
    cluster_source: str,
    candidate_issue_id: int | None,
    final_issue_id: int | None,
    decision: str,
    similarity: float | None,
    canonical_similarity: float | None,
    centroid_similarity: float | None,
    event_consistency_status: str | None,
    event_consistency_reasons: list[str] | None,
    shared_case_anchors: list[str] | None,
    assignment_version: str,
) -> None:
    with db_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                insert into social_issue_cluster_assignment_history (
                    cluster_run_id, cluster_id, cluster_source, candidate_issue_id,
                    final_issue_id, decision, similarity, canonical_similarity,
                    centroid_similarity, event_consistency_status,
                    event_consistency_reasons, shared_case_anchors,
                    assignment_version, created_at
                ) values (
                    %s, %s, %s, %s,
                    %s, %s, %s, %s,
                    %s, %s,
                    %s::jsonb, %s::jsonb,
                    %s, now()
                )
                """,
                (
                    cluster_run_id,
                    cluster_id,
                    cluster_source,
                    candidate_issue_id,
                    final_issue_id,
                    decision,
                    similarity,
                    canonical_similarity,
                    centroid_similarity,
                    event_consistency_status,
                    json.dumps(event_consistency_reasons or []),
                    json.dumps(shared_case_anchors or []),
                    assignment_version,
                ),
            )
        connection.commit()


def has_do_not_merge_history(*, left_issue_id: int, right_issue_id: int) -> bool:
    with db_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                select exists (
                    select 1
                    from social_issue_merge_history
                    where decision = 'DO_NOT_MERGE'
                      and least(survivor_issue_id, source_issue_id) = least(%s, %s)
                      and greatest(survivor_issue_id, source_issue_id) = greatest(%s, %s)
                )
                """,
                (left_issue_id, right_issue_id, left_issue_id, right_issue_id),
            )
            row = cursor.fetchone()
    return bool(row[0]) if row is not None else False


def _ensure_pending_assignments_for_completed_embeddings(
    *,
    platform: str,
    embedding_model: str,
    embedding_version: str,
    assignment_version: str,
) -> int:
    now = datetime.now(UTC)
    with db_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                insert into social_content_issue_assignments (
                    social_content_id, assignment_version, assignment_status,
                    created_at, updated_at
                )
                select c.id, %s, 'PENDING', %s, %s
                from social_contents c
                join social_content_embeddings emb
                  on emb.social_content_id = c.id
                 and emb.embedding_model = %s
                 and emb.embedding_version = %s
                join lateral (
                    select e.id
                    from social_content_enrichments e
                    where e.social_content_id = c.id
                      and e.enrichment_status = 'DONE'
                      and e.should_enrich = true
                      and e.primary_topic is not null
                      and e.subtopic is not null
                    order by e.processed_at desc nulls last, e.id desc
                    limit 1
                ) e on true
                left join social_content_issue_assignments ass
                  on ass.social_content_id = c.id
                 and ass.assignment_version = %s
                where c.platform = %s
                  and emb.embedding_status = 'COMPLETED'
                  and emb.embedding is not null
                  and ass.id is null
                on conflict (social_content_id, assignment_version) do nothing
                """,
                (
                    assignment_version,
                    now,
                    now,
                    embedding_model,
                    embedding_version,
                    assignment_version,
                    platform,
                ),
            )
            inserted = int(cursor.rowcount or 0)
        connection.commit()
    return inserted


def _normalize_metadata_value(value: Any) -> str:
    raw = str(value or "").strip().casefold()
    if raw in {"", "none", "null", "-"}:
        return ""
    return " ".join(raw.split())


def _top_labels(rows: list[tuple[str, str]], *, limit: int) -> list[str]:
    counts: dict[str, dict[str, Any]] = {}
    for key, label in rows:
        if not key:
            continue
        entry = counts.setdefault(key, {"label": label or key, "count": 0})
        entry["count"] += 1
    ordered = sorted(counts.values(), key=lambda item: int(item["count"]), reverse=True)
    return [str(item["label"])[:180] for item in ordered[:limit]]


def _mean_vector(vectors: list[list[float]]) -> list[float] | None:
    if not vectors:
        return None
    width = len(vectors[0])
    if width == 0:
        return None
    return [float(sum(vector[index] for vector in vectors) / len(vectors)) for index in range(width)]


def _refresh_issue_metadata_in_cursor(
    cursor: Any,
    *,
    issue_id: int,
    assignment_version: str,
    canonical_embedding: list[float] | None,
) -> None:
    cursor.execute(
        """
        select
            c.published_at,
            c.created_at,
            emb.embedding,
            e.main_entity,
            e.location,
            e.event_date,
            ass.similarity,
            ass.event_consistency_status,
            ass.relation_type
        from social_content_issue_assignments ass
        join social_contents c on c.id = ass.social_content_id
        join social_content_embeddings emb
          on emb.social_content_id = c.id
         and emb.embedding_model = %s
         and emb.embedding_version = %s
         and emb.embedding_status = 'COMPLETED'
         and emb.embedding is not null
        left join lateral (
            select e.main_entity, e.location, e.event_date
            from social_content_enrichments e
            where e.social_content_id = c.id
              and e.enrichment_status = 'DONE'
              and e.should_enrich = true
            order by e.processed_at desc nulls last, e.id desc
            limit 1
        ) e on true
        where ass.issue_id = %s
          and ass.assignment_version = %s
          and ass.assignment_status = 'ASSIGNED'
        """,
        (
            settings.issue_detection_embedding_model,
            settings.issue_detection_embedding_version,
            issue_id,
            assignment_version,
        ),
    )
    rows = cursor.fetchall()
    if not rows:
        return
    trusted_vectors: list[list[float]] = []
    fallback_vectors: list[list[float]] = []
    entities: list[tuple[str, str]] = []
    locations: list[tuple[str, str]] = []
    event_dates: list[str] = []
    seen_values: list[Any] = []
    for row in rows:
        (
            published_at,
            created_at,
            embedding,
            main_entity_value,
            location_value,
            event_date_value,
            similarity,
            event_consistency_status,
            relation_type,
        ) = row
        if embedding is not None:
            vector = list(embedding)
            fallback_vectors.append(vector)
            if (
                (similarity is None or float(similarity) >= settings.issue_detection_assignment_threshold)
                and str(event_consistency_status or "UNKNOWN") in {"CONSISTENT", "UNKNOWN"}
                and str(relation_type or "CORE_EVENT") == "CORE_EVENT"
            ):
                trusted_vectors.append(vector)
        normalized_entity = _normalize_metadata_value(main_entity_value)
        if normalized_entity:
            entities.append((normalized_entity, str(main_entity_value or "").strip()))
        normalized_location = _normalize_metadata_value(location_value)
        if normalized_location:
            locations.append((normalized_location, str(location_value or "").strip()))
        if event_date_value:
            event_dates.append(
                event_date_value.isoformat() if hasattr(event_date_value, "isoformat") else str(event_date_value)
            )
        if published_at is not None or created_at is not None:
            seen_values.append(published_at or created_at)
    vectors = trusted_vectors or fallback_vectors
    centroid_embedding = _mean_vector(vectors)
    top_entities = _top_labels(entities, limit=10)
    top_locations = _top_labels(locations, limit=10)
    main_entity = top_entities[0] if top_entities else None
    primary_location = top_locations[0] if top_locations else None
    event_start_date = min(event_dates) if event_dates else None
    event_end_date = max(event_dates) if event_dates else None
    event_date = event_start_date if event_start_date == event_end_date else None
    update_parts = [
        "content_count = %s",
        "member_count = %s",
        "main_entity = %s",
        "related_entities = %s::jsonb",
        "location = %s",
        "primary_location = %s",
        "locations = %s::jsonb",
        "event_date = %s::date",
        "event_start_date = %s::date",
        "event_end_date = %s::date",
        "first_seen_at = %s",
        "last_seen_at = %s",
        "updated_at = now()",
    ]
    params: list[Any] = [
        len(rows),
        len(rows),
        main_entity,
        json.dumps(top_entities),
        primary_location,
        primary_location,
        json.dumps(top_locations),
        event_date,
        event_start_date,
        event_end_date,
        min(seen_values) if seen_values else None,
        max(seen_values) if seen_values else None,
    ]
    if centroid_embedding is not None:
        update_parts.append("centroid_embedding = %s")
        params.append(centroid_embedding)
    if canonical_embedding is not None:
        update_parts.append("canonical_embedding = %s")
        params.append(canonical_embedding)
    params.append(issue_id)
    cursor.execute(
        f"""
        update social_issues
        set {", ".join(update_parts)}
        where id = %s
        """,
        params,
    )


def refresh_issue_metadata(
    *,
    issue_id: int,
    assignment_version: str,
    canonical_embedding: list[float] | None = None,
) -> None:
    with db_connection() as connection:
        with connection.cursor() as cursor:
            _refresh_issue_metadata_in_cursor(
                cursor,
                issue_id=issue_id,
                assignment_version=assignment_version,
                canonical_embedding=canonical_embedding,
            )
        connection.commit()


def assign_content_to_issue(
    *,
    content_id: int,
    issue_id: int,
    similarity: float,
    assignment_version: str,
    update_centroid: bool,
    content_embedding: list[float],
    similarity_source: str | None = None,
    event_consistency_status: str | None = None,
    event_consistency_reasons: list[str] | None = None,
    relation_type: str | None = None,
    shared_case_anchors: list[str] | None = None,
    assignment_reason: str | None = None,
) -> None:
    now = datetime.now(UTC)
    with db_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                insert into social_content_issue_assignments (
                    social_content_id, assignment_version, assignment_status,
                    issue_id, similarity, similarity_source, event_consistency_status,
                    event_consistency_reasons, relation_type, shared_case_anchors,
                    assignment_reason, cluster_id, assigned_at, created_at, updated_at
                ) values (
                    %s, %s, 'ASSIGNED',
                    %s, %s, %s, %s,
                    %s::jsonb, %s, %s::jsonb,
                    %s, null, %s, %s, %s
                )
                on conflict (social_content_id, assignment_version) do update
                set assignment_status = 'ASSIGNED',
                    issue_id = excluded.issue_id,
                    similarity = excluded.similarity,
                    similarity_source = excluded.similarity_source,
                    event_consistency_status = excluded.event_consistency_status,
                    event_consistency_reasons = excluded.event_consistency_reasons,
                    relation_type = excluded.relation_type,
                    shared_case_anchors = excluded.shared_case_anchors,
                    assignment_reason = excluded.assignment_reason,
                    cluster_id = null,
                    assigned_at = excluded.assigned_at,
                    updated_at = excluded.updated_at
                where social_content_issue_assignments.issue_id is null
                   or social_content_issue_assignments.issue_id = excluded.issue_id
                returning id
                """,
                (
                    content_id,
                    assignment_version,
                    issue_id,
                    similarity,
                    similarity_source,
                    event_consistency_status,
                    json.dumps(event_consistency_reasons or []),
                    relation_type,
                    json.dumps(shared_case_anchors or []),
                    assignment_reason,
                    now,
                    now,
                    now,
                ),
            )
            if cursor.fetchone() is not None:
                if update_centroid:
                    cursor.execute(
                        """
                        update social_issues
                        set centroid_embedding = (
                                select array_agg(((old.value * 0.90) + (new.value * 0.10)) order by old.idx)
                                from unnest(centroid_embedding) with ordinality old(value, idx)
                                join unnest(%s::double precision[]) with ordinality new(value, idx)
                                  on old.idx = new.idx
                        ),
                            last_seen_at = %s,
                            content_count = content_count + 1,
                            updated_at = %s
                        where id = %s
                        """,
                        (content_embedding, now, now, issue_id),
                    )
                else:
                    cursor.execute(
                        """
                        update social_issues
                        set last_seen_at = %s,
                            content_count = content_count + 1,
                            updated_at = %s
                        where id = %s
                        """,
                        (now, now, issue_id),
                    )
                _refresh_issue_metadata_in_cursor(
                    cursor,
                    issue_id=issue_id,
                    assignment_version=assignment_version,
                    canonical_embedding=None,
                )
        connection.commit()


def list_cluster_candidates(
    *,
    platform: str,
    embedding_model: str,
    embedding_version: str,
    assignment_version: str,
    backfill_days: int,
    limit: int | None = None,
    force_reprocess: bool = False,
) -> list[dict[str, Any]]:
    _ensure_pending_assignments_for_completed_embeddings(
        platform=platform,
        embedding_model=embedding_model,
        embedding_version=embedding_version,
        assignment_version=assignment_version,
    )
    assignment_clause = (
        "true"
        if force_reprocess
        else """
             ass.issue_id is null
             and (
               ass.assignment_status = 'PENDING'
               or (
                 ass.assignment_status = 'LOW_CONFIDENCE'
                 and ass.cluster_retry_count < %s
               )
             )
        """
    )
    params: list[Any] = [assignment_version, platform, embedding_model, embedding_version]
    if not force_reprocess:
        params.append(settings.issue_detection_low_confidence_cluster_retry_limit)
    params.append(f"{backfill_days} days")
    with db_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                f"""
                select
                    c.id,
                    emb.embedding,
                    c.caption_clean,
                    e.primary_topic,
                    e.subtopic,
                    e.main_entity,
                    e.main_event,
                    e.location,
                    e.event_date,
                    coalesce(c.published_at, c.created_at),
                    c.author_username,
                    ass.assignment_status,
                    ass.cluster_retry_count
                from social_contents c
                join social_content_embeddings emb on emb.social_content_id = c.id
                join social_content_issue_assignments ass
                  on ass.social_content_id = c.id
                 and ass.assignment_version = %s
                join lateral (
                    select e.primary_topic, e.subtopic, e.main_entity, e.main_event, e.location, e.event_date
                    from social_content_enrichments e
                    where e.social_content_id = c.id
                      and e.enrichment_status = 'DONE'
                      and e.should_enrich = true
                      and e.primary_topic is not null
                      and e.subtopic is not null
                    order by e.processed_at desc nulls last, e.id desc
                    limit 1
                ) e on true
                where c.platform = %s
                  and emb.embedding_model = %s
                  and emb.embedding_version = %s
                  and emb.embedding_status = 'COMPLETED'
                  and emb.embedding is not null
                  and {assignment_clause}
                  and coalesce(c.published_at, c.created_at) >= now() - %s::interval
                order by e.primary_topic asc, e.subtopic asc nulls last, coalesce(c.published_at, c.created_at) asc, c.id asc
                """,
                params,
            )
            rows = cursor.fetchall()

    candidates = [
        {
            "id": int(row[0]),
            "embedding": list(row[1]),
            "caption_clean": row[2],
            "primary_topic": str(row[3]),
            "subtopic": row[4],
            "main_entity": row[5],
            "main_event": row[6],
            "location": row[7],
            "event_date": row[8],
            "seen_at": row[9],
            "author_username": row[10],
            "assignment_status": row[11],
            "cluster_retry_count": int(row[12] or 0),
        }
        for row in rows
    ]
    if limit is not None:
        return candidates[:limit]
    return candidates


def clear_pending_cluster_members(
    *,
    platform: str,
    embedding_model: str,
    embedding_version: str,
    assignment_version: str,
    backfill_days: int | None = None,
    content_ids: list[int] | None = None,
) -> int:
    if content_ids is not None and not content_ids:
        return 0
    filters = [
        "c.platform = %s",
        "emb.embedding_model = %s",
        "emb.embedding_version = %s",
        "emb.embedding_status = 'COMPLETED'",
        "ass.assignment_version = %s",
        "ass.issue_id is null",
        "ass.cluster_id is not null",
        """(
            ass.assignment_status = 'PENDING'
            or (
              ass.assignment_status = 'LOW_CONFIDENCE'
              and ass.cluster_retry_count < %s
            )
        )""",
    ]
    params: list[Any] = [
        platform,
        embedding_model,
        embedding_version,
        assignment_version,
        settings.issue_detection_low_confidence_cluster_retry_limit,
    ]
    if content_ids is not None:
        filters.append("ass.social_content_id = any(%s)")
        params.append([int(content_id) for content_id in content_ids])
    elif backfill_days is not None:
        filters.append("coalesce(c.published_at, c.created_at) >= now() - %s::interval")
        params.append(f"{int(backfill_days)} days")
    with db_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                f"""
                update social_content_issue_assignments ass
                set cluster_id = null,
                    cluster_probability = null,
                    cluster_outlier_score = null,
                    updated_at = now()
                from social_contents c
                join social_content_embeddings emb
                  on emb.social_content_id = c.id
                where ass.social_content_id = c.id
                  and {" and ".join(filters)}
                """,
                params,
            )
            cleared = int(cursor.rowcount or 0)
        connection.commit()
    return cleared


def mark_cluster_members(
    *,
    cluster_id: str,
    members: list[dict[str, Any]],
    assignment_version: str,
) -> None:
    if not members:
        return
    with db_connection() as connection:
        with connection.cursor() as cursor:
            cursor.executemany(
                """
                update social_content_issue_assignments
                set cluster_id = %s,
                    cluster_probability = %s,
                    cluster_outlier_score = %s,
                    updated_at = now()
                where social_content_id = %s
                  and assignment_version = %s
                  and issue_id is null
                  and (
                    assignment_status = 'PENDING'
                    or (
                      assignment_status = 'LOW_CONFIDENCE'
                      and cluster_retry_count < %s
                    )
                  )
                """,
                [
                    (
                        cluster_id,
                        item.get("cluster_probability"),
                        item.get("cluster_outlier_score"),
                        int(item["id"]),
                        assignment_version,
                        settings.issue_detection_low_confidence_cluster_retry_limit,
                    )
                    for item in members
                ],
            )
        connection.commit()


def list_cluster_member_fingerprints(
    *,
    platform: str,
    embedding_model: str,
    embedding_version: str,
    assignment_version: str,
) -> set[str]:
    with db_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                select array_agg(m.social_content_id order by m.social_content_id)
                from social_issue_cluster_runs r
                join social_issue_cluster_snapshots s on s.cluster_run_id = r.id
                join social_issue_cluster_snapshot_members m on m.cluster_snapshot_id = s.id
                where r.platform = %s
                  and r.embedding_model = %s
                  and r.embedding_version = %s
                  and r.assignment_version = %s
                group by s.id
                """,
                (platform, embedding_model, embedding_version, assignment_version),
            )
            rows = cursor.fetchall()
    return {_cluster_member_fingerprint(list(row[0] or [])) for row in rows}


def list_cluster_member_fingerprint_statuses(
    *,
    platform: str,
    embedding_model: str,
    embedding_version: str,
    assignment_version: str,
) -> dict[str, str]:
    with db_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                select s.status, array_agg(m.social_content_id order by m.social_content_id)
                from social_issue_cluster_runs r
                join social_issue_cluster_snapshots s on s.cluster_run_id = r.id
                join social_issue_cluster_snapshot_members m on m.cluster_snapshot_id = s.id
                where r.platform = %s
                  and r.embedding_model = %s
                  and r.embedding_version = %s
                  and r.assignment_version = %s
                group by s.id, s.status, s.created_at
                order by s.created_at desc
                """,
                (platform, embedding_model, embedding_version, assignment_version),
            )
            rows = cursor.fetchall()
    statuses: dict[str, str] = {}
    for status, content_ids in rows:
        fingerprint = _cluster_member_fingerprint(list(content_ids or []))
        statuses.setdefault(fingerprint, str(status))
    return statuses


def find_reusable_cluster_preview_run(
    *,
    platform: str,
    embedding_model: str,
    embedding_version: str,
    assignment_version: str,
    backfill_mode: bool,
    range_start: datetime | None,
    range_end: datetime | None,
    source_job_id: UUID | None,
    payload: dict[str, Any],
    clusters: list[dict[str, Any]],
) -> UUID | None:
    if not clusters:
        return None
    target_fingerprints = sorted(
        _cluster_member_fingerprint([int(member["id"]) for member in cluster["members"]])
        for cluster in clusters
    )
    reusable_statuses = {"PREVIEW", "ALREADY_PREVIEWED", "PREVIOUSLY_REJECTED", "ALREADY_PROCESSED"}
    preview_match: UUID | None = None
    diagnostic_match: UUID | None = None
    with db_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                select
                    r.id,
                    s.status,
                    array_agg(m.social_content_id order by m.social_content_id)
                from social_issue_cluster_runs r
                join social_issue_cluster_snapshots s on s.cluster_run_id = r.id
                join social_issue_cluster_snapshot_members m on m.cluster_snapshot_id = s.id
                where r.platform = %s
                  and r.embedding_model = %s
                  and r.embedding_version = %s
                  and r.assignment_version = %s
                  and r.backfill_mode = %s
                  and r.status <> 'COMMITTED'
                group by r.id, s.id, s.status, r.updated_at, r.created_at
                order by r.updated_at desc, r.created_at desc
                """,
                (platform, embedding_model, embedding_version, assignment_version, backfill_mode),
            )
            rows = cursor.fetchall()

            grouped: dict[UUID, list[tuple[str, str]]] = {}
            for run_id, status, content_ids in rows:
                fingerprint = _cluster_member_fingerprint(list(content_ids or []))
                grouped.setdefault(run_id, []).append((fingerprint, str(status)))

            for run_id, snapshots in grouped.items():
                fingerprints = sorted(fingerprint for fingerprint, _status in snapshots)
                statuses = {status for _fingerprint, status in snapshots}
                if fingerprints != target_fingerprints or not statuses.issubset(reusable_statuses):
                    continue
                if statuses == {"PREVIEW"}:
                    preview_match = run_id
                    break
                if diagnostic_match is None:
                    diagnostic_match = run_id

            reusable_run_id = preview_match or diagnostic_match
            if reusable_run_id is None:
                return None
            cursor.execute(
                """
                update social_issue_cluster_runs
                set range_start = %s,
                    range_end = %s,
                    source_job_id = %s,
                    payload_json = %s::jsonb,
                    updated_at = now()
                where id = %s
                """,
                (range_start, range_end, source_job_id, json.dumps(payload), reusable_run_id),
            )
        connection.commit()
    return reusable_run_id


def create_cluster_preview_run(
    *,
    platform: str,
    embedding_model: str,
    embedding_version: str,
    assignment_version: str,
    backfill_mode: bool,
    range_start: datetime | None,
    range_end: datetime | None,
    source_job_id: UUID | None,
    payload: dict[str, Any],
    clusters: list[dict[str, Any]],
) -> UUID:
    run_id = uuid4()
    now = datetime.now(UTC)
    content_count = sum(len(cluster["members"]) for cluster in clusters)
    with db_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                insert into social_issue_cluster_runs (
                    id, platform, embedding_model, embedding_version, assignment_version,
                    backfill_mode, range_start, range_end, status, cluster_count,
                    content_count, source_job_id, payload_json, created_at, updated_at
                ) values (
                    %s, %s, %s, %s, %s,
                    %s, %s, %s, 'READY', %s,
                    %s, %s, %s::jsonb, %s, %s
                )
                """,
                (
                    run_id,
                    platform,
                    embedding_model,
                    embedding_version,
                    assignment_version,
                    backfill_mode,
                    range_start,
                    range_end,
                    len(clusters),
                    content_count,
                    source_job_id,
                    json.dumps(payload),
                    now,
                    now,
                ),
            )
            for cluster in clusters:
                cursor.execute(
                    """
                    insert into social_issue_cluster_snapshots (
                        cluster_run_id, cluster_id, primary_topic, subtopic, status,
                        mean_pairwise_similarity, min_pairwise_similarity,
                        p10_pairwise_similarity, cluster_diameter,
                        detected_subcluster_count, created_at, updated_at
                    ) values (
                        %s, %s, %s, %s, %s,
                        %s, %s,
                        %s, %s,
                        %s, %s, %s
                    )
                    returning id
                    """,
                    (
                        run_id,
                        cluster["cluster_id"],
                        cluster["primary_topic"],
                        cluster.get("subtopic"),
                        cluster.get("status") or "PREVIEW",
                        cluster.get("mean_pairwise_similarity"),
                        cluster.get("min_pairwise_similarity"),
                        cluster.get("p10_pairwise_similarity"),
                        cluster.get("cluster_diameter"),
                        cluster.get("detected_subcluster_count") or 1,
                        now,
                        now,
                    ),
                )
                row = cursor.fetchone()
                if row is None:
                    continue
                snapshot_id = int(row[0])
                cursor.executemany(
                    """
                    insert into social_issue_cluster_snapshot_members (
                        cluster_snapshot_id, social_content_id, embedding, caption_clean,
                        author_username, published_at, primary_topic, subtopic,
                        cluster_probability, cluster_outlier_score, created_at
                    ) values (
                        %s, %s, %s, %s,
                        %s, %s, %s, %s,
                        %s, %s, %s
                    )
                    on conflict (cluster_snapshot_id, social_content_id) do nothing
                    """,
                    [
                        (
                            snapshot_id,
                            int(member["id"]),
                            member["embedding"],
                            member.get("caption_clean"),
                            member.get("author_username"),
                            member.get("published_at") or member.get("seen_at"),
                            member.get("primary_topic") or cluster["primary_topic"],
                            member.get("subtopic") or cluster.get("subtopic"),
                            member.get("cluster_probability"),
                            member.get("cluster_outlier_score"),
                            now,
                        )
                        for member in cluster["members"]
                    ],
                )
        connection.commit()
    return run_id


def get_latest_cluster_preview_run(
    *,
    platform: str,
    embedding_model: str,
    embedding_version: str,
    assignment_version: str,
) -> dict[str, Any] | None:
    with db_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                select id, platform, embedding_model, embedding_version, assignment_version,
                       backfill_mode, range_start, range_end, status, cluster_count,
                       content_count, source_job_id, payload_json, created_at, updated_at
                from social_issue_cluster_runs
                where platform = %s
                  and embedding_model = %s
                  and embedding_version = %s
                  and assignment_version = %s
                order by updated_at desc, created_at desc
                limit 1
                """,
                (platform, embedding_model, embedding_version, assignment_version),
            )
            row = cursor.fetchone()
    if row is None:
        return None
    return {
        "id": row[0],
        "platform": row[1],
        "embedding_model": row[2],
        "embedding_version": row[3],
        "assignment_version": row[4],
        "backfill_mode": bool(row[5]),
        "range_start": row[6],
        "range_end": row[7],
        "status": row[8],
        "cluster_count": int(row[9]),
        "content_count": int(row[10]),
        "source_job_id": row[11],
        "payload": row[12] or {},
        "created_at": row[13],
        "updated_at": row[14],
    }


def get_cluster_preview_run(*, cluster_run_id: UUID) -> dict[str, Any] | None:
    with db_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                select id, platform, embedding_model, embedding_version, assignment_version,
                       backfill_mode, range_start, range_end, status, cluster_count,
                       content_count, source_job_id, payload_json, created_at, updated_at
                from social_issue_cluster_runs
                where id = %s
                limit 1
                """,
                (cluster_run_id,),
            )
            row = cursor.fetchone()
    if row is None:
        return None
    return {
        "id": row[0],
        "platform": row[1],
        "embedding_model": row[2],
        "embedding_version": row[3],
        "assignment_version": row[4],
        "backfill_mode": bool(row[5]),
        "range_start": row[6],
        "range_end": row[7],
        "status": row[8],
        "cluster_count": int(row[9]),
        "content_count": int(row[10]),
        "source_job_id": row[11],
        "payload": row[12] or {},
        "created_at": row[13],
        "updated_at": row[14],
    }


def update_cluster_preview_run_status(*, cluster_run_id: UUID, status: str) -> None:
    with db_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                update social_issue_cluster_runs
                set status = %s,
                    updated_at = now()
                where id = %s
                """,
                (status, cluster_run_id),
            )
        connection.commit()


def list_cluster_preview_snapshots(
    *,
    cluster_run_id: UUID,
    limit: int,
    statuses: list[str] | None = None,
    cluster_ids: list[str] | None = None,
) -> list[dict[str, Any]]:
    params: list[Any] = [cluster_run_id]
    filters = ["s.cluster_run_id = %s"]
    if statuses:
        filters.append("s.status = any(%s)")
        params.append(statuses)
    if cluster_ids:
        filters.append("s.cluster_id = any(%s)")
        params.append(cluster_ids)
    where_clause = " and ".join(filters)
    with db_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                f"""
                select
                    s.id,
                    s.cluster_id,
                    s.primary_topic,
                    s.subtopic,
                    s.status,
                    s.generated_issue_id,
                    s.rejection_reason,
                    s.mean_pairwise_similarity,
                    s.min_pairwise_similarity,
                    s.p10_pairwise_similarity,
                    s.cluster_diameter,
                    s.detected_subcluster_count,
                    m.social_content_id,
                    m.embedding,
                    m.caption_clean,
                    m.primary_topic,
                    m.subtopic,
                    m.cluster_probability,
                    m.cluster_outlier_score,
                    m.author_username,
                    m.published_at,
                    ass.assignment_status,
                    ass.cluster_retry_count,
                    e.main_entity,
                    e.main_event,
                    e.location,
                    e.event_date
                from social_issue_cluster_snapshots s
                join social_issue_cluster_runs r on r.id = s.cluster_run_id
                join social_issue_cluster_snapshot_members m
                  on m.cluster_snapshot_id = s.id
                left join social_content_issue_assignments ass
                  on ass.social_content_id = m.social_content_id
                 and ass.assignment_version = r.assignment_version
                left join lateral (
                    select e.main_entity, e.main_event, e.location, e.event_date
                    from social_content_enrichments e
                    where e.social_content_id = m.social_content_id
                    order by e.processed_at desc nulls last, e.id desc
                    limit 1
                ) e on true
                where {where_clause}
                order by s.created_at asc, s.cluster_id asc, m.social_content_id asc
                """,
                params,
            )
            rows = cursor.fetchall()

    grouped: dict[str, dict[str, Any]] = {}
    for row in rows:
        cluster_id = str(row[1])
        if cluster_id not in grouped:
            if len(grouped) >= limit:
                continue
            grouped[cluster_id] = {
                "snapshot_id": int(row[0]),
                "cluster_run_id": cluster_run_id,
                "cluster_id": cluster_id,
                "primary_topic": row[2],
                "subtopic": row[3],
                "status": row[4],
                "generated_issue_id": int(row[5]) if row[5] is not None else None,
                "rejection_reason": row[6],
                "mean_pairwise_similarity": float(row[7]) if row[7] is not None else None,
                "min_pairwise_similarity": float(row[8]) if row[8] is not None else None,
                "p10_pairwise_similarity": float(row[9]) if row[9] is not None else None,
                "cluster_diameter": float(row[10]) if row[10] is not None else None,
                "detected_subcluster_count": int(row[11] or 1),
                "members": [],
            }
        grouped[cluster_id]["members"].append(
            {
                "id": int(row[12]),
                "embedding": list(row[13]),
                "caption_clean": row[14],
                "primary_topic": row[15],
                "subtopic": row[16],
                "cluster_probability": float(row[17]) if row[17] is not None else None,
                "cluster_outlier_score": float(row[18]) if row[18] is not None else None,
                "author_username": row[19],
                "published_at": row[20],
                "assignment_status": row[21] or "PENDING",
                "cluster_retry_count": int(row[22] or 0),
                "main_entity": row[23],
                "main_event": row[24],
                "location": row[25],
                "event_date": row[26],
            }
        )
    return list(grouped.values())


def update_cluster_preview_snapshot_status(
    *,
    cluster_run_id: UUID,
    cluster_id: str,
    status: str,
    generated_issue_id: int | None = None,
    rejection_reason: str | None = None,
) -> None:
    with db_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                update social_issue_cluster_snapshots
                set status = %s,
                    generated_issue_id = coalesce(%s, generated_issue_id),
                    rejection_reason = %s,
                    updated_at = now()
                where cluster_run_id = %s
                  and cluster_id = %s
                """,
                (status, generated_issue_id, rejection_reason, cluster_run_id, cluster_id),
            )
        connection.commit()


def list_pending_clusters(
    *,
    platform: str,
    embedding_model: str,
    embedding_version: str,
    assignment_version: str,
    limit: int,
) -> list[dict[str, Any]]:
    with db_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                select
                    ass.cluster_id,
                    c.id,
                    emb.embedding,
                    c.caption_clean,
                    e.primary_topic,
                    e.subtopic,
                    ass.cluster_probability,
                    ass.cluster_outlier_score,
                    c.author_username,
                    c.published_at,
                    e.main_entity,
                    e.main_event,
                    e.location,
                    e.event_date,
                    ass.similarity_source,
                    ass.event_consistency_status,
                    ass.event_consistency_reasons,
                    ass.assignment_status,
                    ass.cluster_retry_count
                from social_contents c
                join social_content_embeddings emb on emb.social_content_id = c.id
                join social_content_issue_assignments ass
                  on ass.social_content_id = c.id
                 and ass.assignment_version = %s
                join lateral (
                    select e.primary_topic, e.subtopic, e.main_entity, e.main_event, e.location, e.event_date
                    from social_content_enrichments e
                    where e.social_content_id = c.id
                      and e.enrichment_status = 'DONE'
                      and e.should_enrich = true
                    order by e.processed_at desc nulls last, e.id desc
                    limit 1
                ) e on true
                where c.platform = %s
                  and ass.cluster_id is not null
                  and emb.embedding_model = %s
                  and emb.embedding_version = %s
                  and emb.embedding_status = 'COMPLETED'
                  and emb.embedding is not null
                  and ass.issue_id is null
                  and (
                    ass.assignment_status = 'PENDING'
                    or (
                      ass.assignment_status = 'LOW_CONFIDENCE'
                      and ass.cluster_retry_count < %s
                    )
                  )
                order by ass.cluster_id asc, c.id asc
                """,
                (
                    assignment_version,
                    platform,
                    embedding_model,
                    embedding_version,
                    settings.issue_detection_low_confidence_cluster_retry_limit,
                ),
            )
            rows = cursor.fetchall()

    grouped: dict[str, dict[str, Any]] = {}
    for row in rows:
        cluster_id = str(row[0])
        if cluster_id not in grouped:
            if len(grouped) >= limit:
                continue
            grouped[cluster_id] = {
                "cluster_id": cluster_id,
                "primary_topic": row[4],
                "subtopic": row[5],
                "members": [],
            }
        grouped[cluster_id]["members"].append(
            {
                "id": int(row[1]),
                "embedding": list(row[2]),
                "caption_clean": row[3],
                "primary_topic": row[4],
                "subtopic": row[5],
                "cluster_probability": float(row[6]) if row[6] is not None else None,
                "cluster_outlier_score": float(row[7]) if row[7] is not None else None,
                "author_username": row[8],
                "published_at": row[9],
                "main_entity": row[10],
                "main_event": row[11],
                "location": row[12],
                "event_date": row[13],
                "similarity_source": row[14],
                "event_consistency_status": row[15],
                "event_consistency_reasons": row[16] or [],
                "assignment_status": row[17] or "PENDING",
                "cluster_retry_count": int(row[18] or 0),
            }
        )
    return list(grouped.values())


def create_issue(
    *,
    name: str,
    issue_scope: str,
    primary_topic: str,
    subtopic: str | None,
    centroid_embedding: list[float],
    prompt_version: str,
    content_count: int,
    canonical_embedding: list[float] | None = None,
    event_type: str | None = None,
    main_entity: str | None = None,
    location: str | None = None,
    event_date: str | None = None,
    canonical_event_summary: str | None = None,
) -> int | None:
    if content_count < 1:
        return None
    now = datetime.now(UTC)
    with db_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                insert into social_issues (
                    name, issue_scope, primary_topic, subtopic, centroid_embedding, canonical_embedding,
                    status, first_seen_at, last_seen_at, content_count, member_count, prompt_version,
                    event_type, main_entity, location, event_date, canonical_event_summary,
                    primary_location, locations, related_entities, event_start_date, event_end_date,
                    created_at, updated_at
                ) values (
                    %s, %s, %s, %s, %s, %s,
                    'ACTIVE', %s, %s, %s, %s, %s,
                    %s, %s, %s, %s::date, %s,
                    %s, %s::jsonb, %s::jsonb, %s::date, %s::date,
                    %s, %s
                )
                returning id
                """,
                (
                    name,
                    issue_scope,
                    primary_topic,
                    subtopic,
                    centroid_embedding,
                    canonical_embedding or centroid_embedding,
                    now,
                    now,
                    content_count,
                    content_count,
                    prompt_version,
                    event_type,
                    main_entity,
                    location,
                    event_date,
                    canonical_event_summary,
                    location,
                    json.dumps([location] if location else []),
                    json.dumps([main_entity] if main_entity else []),
                    event_date,
                    event_date,
                    now,
                    now,
                ),
            )
            row = cursor.fetchone()
            issue_id = int(row[0]) if row is not None else None
        connection.commit()
    return issue_id


def apply_issue_assignment_results(
    *,
    issue_id: int | None,
    cluster_id: str,
    assignment_version: str,
    results: list[dict[str, Any]],
    force_reprocess: bool = False,
) -> dict[str, int]:
    if not results:
        return {"assigned": 0, "low_confidence": 0, "pending": 0}
    now = datetime.now(UTC)
    assigned_count = 0
    low_confidence_count = 0
    pending_count = 0
    with db_connection() as connection:
        with connection.cursor() as cursor:
            for item in results:
                cursor.execute(
                    """
                update social_content_issue_assignments
                set assignment_status = %s,
                    issue_id = %s,
                    similarity = %s,
                    similarity_source = %s,
                    event_consistency_status = %s,
                    event_consistency_reasons = %s::jsonb,
                    relation_type = %s,
                    shared_case_anchors = %s::jsonb,
                    assignment_reason = %s,
                    cluster_id = %s,
                    cluster_probability = %s,
                    cluster_outlier_score = %s,
                    cluster_retry_count = cluster_retry_count + case when %s = 'LOW_CONFIDENCE' then 1 else 0 end,
                    assigned_at = %s,
                    updated_at = %s
                where social_content_id = %s
                  and assignment_version = %s
                  and (
                    %s
                    or issue_id is null
                    or issue_id = %s
                    or assignment_status <> 'ASSIGNED'
                  )
                """,
                    (
                        item["assignment_status"],
                        issue_id if item["assignment_status"] == "ASSIGNED" else None,
                        item.get("similarity"),
                        item.get("similarity_source"),
                        item.get("event_consistency_status"),
                        json.dumps(item.get("event_consistency_reasons") or []),
                        item.get("relation_type"),
                        json.dumps(item.get("shared_case_anchors") or []),
                        item.get("assignment_reason"),
                        cluster_id,
                        item.get("cluster_probability"),
                        item.get("cluster_outlier_score"),
                        item["assignment_status"],
                        now if item["assignment_status"] == "ASSIGNED" else None,
                        now,
                        int(item["id"]),
                        assignment_version,
                        force_reprocess,
                        issue_id,
                    ),
                )
                if int(cursor.rowcount or 0) <= 0:
                    continue
                status = str(item["assignment_status"])
                if status == "ASSIGNED":
                    assigned_count += 1
                elif status == "LOW_CONFIDENCE":
                    low_confidence_count += 1
                else:
                    pending_count += 1

            if issue_id is not None and assigned_count > 0:
                _refresh_issue_metadata_in_cursor(
                    cursor,
                    issue_id=issue_id,
                    assignment_version=assignment_version,
                    canonical_embedding=None,
                )
        connection.commit()
    return {
        "assigned": assigned_count,
        "low_confidence": low_confidence_count,
        "pending": pending_count,
    }


def mark_cluster_low_confidence(*, content_ids: list[int], assignment_version: str) -> None:
    if not content_ids:
        return
    with db_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                update social_content_issue_assignments
                set assignment_status = 'LOW_CONFIDENCE',
                    cluster_retry_count = cluster_retry_count + 1,
                    updated_at = now()
                where social_content_id = any(%s)
                  and assignment_version = %s
                  and issue_id is null
                  and assignment_status in ('PENDING', 'LOW_CONFIDENCE')
                """,
                (content_ids, assignment_version),
            )
        connection.commit()


def mark_cluster_failed(*, content_ids: list[int], assignment_version: str) -> None:
    if not content_ids:
        return
    with db_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                update social_content_issue_assignments
                set assignment_status = 'FAILED',
                    updated_at = now()
                where social_content_id = any(%s)
                  and assignment_version = %s
                  and issue_id is null
                  and assignment_status = 'PENDING'
                """,
                (content_ids, assignment_version),
            )
        connection.commit()


def update_issue_lifecycle_statuses(*, cooling_down_after_hours: int, close_after_hours: int) -> dict[str, int]:
    with db_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                update social_issues
                set status = 'COOLING_DOWN',
                    updated_at = now()
                where status = 'ACTIVE'
                  and last_seen_at < now() - %s::interval
                  and last_seen_at >= now() - %s::interval
                """,
                (f"{cooling_down_after_hours} hours", f"{close_after_hours} hours"),
            )
            cooling_down = int(cursor.rowcount or 0)
            cursor.execute(
                """
                update social_issues
                set status = 'CLOSED',
                    updated_at = now()
                where status in ('ACTIVE', 'COOLING_DOWN')
                  and last_seen_at < now() - %s::interval
                """,
                (f"{close_after_hours} hours",),
            )
            closed = int(cursor.rowcount or 0)
        connection.commit()
    return {"cooling_down": cooling_down, "closed": closed}
