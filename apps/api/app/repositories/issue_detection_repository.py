from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from app.db import db_connection

PROCESSING_STALE_INTERVAL = "30 minutes"


def get_issue_detection_candidate_diagnostics(
    *,
    platform: str,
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
                          and c.issue_id is null
                    ) as unassigned_enriched_with_topic_count,
                    count(distinct c.id) filter (
                        where c.platform = %s
                          and e.enrichment_status = 'DONE'
                          and e.should_enrich = true
                          and e.primary_topic is not null
                          and e.subtopic is not null
                          and c.issue_id is null
                          and (
                            c.embedding_status is null
                            or c.embedding_status in ('PENDING', 'FAILED')
                            or (
                              c.embedding_status = 'PROCESSING'
                              and c.updated_at < now() - %s::interval
                            )
                          )
                    ) as embedding_candidate_count,
                    count(distinct c.id) filter (
                        where c.platform = %s
                          and c.embedding_status = 'COMPLETED'
                          and c.embedding is not null
                          and c.issue_assignment_status = 'PENDING'
                          and c.issue_id is null
                    ) as assignment_candidate_count,
                    count(distinct c.id) filter (
                        where c.platform = %s
                          and c.embedding_status = 'COMPLETED'
                          and c.embedding is not null
                          and c.issue_assignment_status = 'PENDING'
                          and c.issue_id is null
                          and coalesce(c.published_at, c.created_at) >= now() - %s::interval
                    ) as assignment_candidate_in_window_count,
                    count(distinct c.id) filter (
                        where c.platform = %s
                          and c.embedding_status = 'COMPLETED'
                          and c.embedding is not null
                          and c.issue_assignment_status = 'PENDING'
                          and c.issue_id is null
                          and coalesce(c.published_at, c.created_at) >= now() - %s::interval
                    ) as cluster_candidate_count
                from social_contents c
                left join social_content_enrichments e on e.social_content_id = c.id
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
    }


def claim_embedding_candidates(
    *,
    platform: str,
    limit: int,
    embedding_model: str,
    embedding_version: str,
    force_reprocess: bool = False,
) -> list[dict[str, Any]]:
    status_clause = (
        "true"
        if force_reprocess
        else """
        (
            c.embedding_status is null
            or c.embedding_status in ('PENDING', 'FAILED')
            or (
                c.embedding_status = 'PROCESSING'
                and c.updated_at < now() - %s::interval
            )
        )
        and c.issue_id is null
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
                    order by c.id asc
                    limit %s
                    for update of c skip locked
                )
                update social_contents c
                set embedding_status = 'PROCESSING',
                    embedding_model = %s,
                    embedding_version = %s,
                    issue_assignment_status = case
                        when c.issue_id is null then 'PENDING'
                        else c.issue_assignment_status
                    end,
                    updated_at = %s
                from candidates
                join lateral (
                    select e.primary_topic, e.subtopic
                    from social_content_enrichments e
                    where e.social_content_id = candidates.id
                      and e.enrichment_status = 'DONE'
                      and e.should_enrich = true
                    order by e.processed_at desc nulls last, e.id desc
                    limit 1
                ) e on true
                where c.id = candidates.id
                returning c.id, c.caption_clean, e.primary_topic, e.subtopic
                """,
                (*params, embedding_model, embedding_version, now),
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
    force_reprocess: bool = False,
) -> None:
    if not embeddings:
        return
    now = datetime.now(UTC)
    with db_connection() as connection:
        with connection.cursor() as cursor:
            cursor.executemany(
                """
                update social_contents
                set embedding_status = 'COMPLETED',
                    embedding_model = %s,
                    embedding_version = %s,
                    embedding = %s,
                    issue_assignment_status = case
                        when issue_id is null then 'PENDING'
                        else issue_assignment_status
                    end,
                    updated_at = %s
                where id = %s
                  and (%s or issue_id is null)
                """,
                [
                    (
                        embedding_model,
                        embedding_version,
                        item["embedding"],
                        now,
                        int(item["id"]),
                        force_reprocess,
                    )
                    for item in embeddings
                ],
            )
        connection.commit()


def mark_embedding_failed(*, content_ids: list[int]) -> None:
    if not content_ids:
        return
    with db_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                update social_contents
                set embedding_status = 'FAILED',
                    updated_at = now()
                where id = any(%s)
                """,
                (content_ids,),
            )
        connection.commit()


def list_assignment_candidates(
    *,
    platform: str,
    limit: int,
    window_days: int,
    force_reprocess: bool = False,
) -> list[dict[str, Any]]:
    assignment_clause = "true" if force_reprocess else "c.issue_assignment_status = 'PENDING' and c.issue_id is null"
    with db_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                f"""
                select c.id, c.embedding, e.primary_topic, e.subtopic, c.published_at
                from social_contents c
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
                where c.platform = %s
                  and c.embedding_status = 'COMPLETED'
                  and c.embedding is not null
                  and {assignment_clause}
                  and coalesce(c.published_at, c.created_at) >= now() - %s::interval
                order by c.id asc
                limit %s
                """,
                (platform, f"{window_days} days", limit),
            )
            rows = cursor.fetchall()

    return [
        {
            "id": int(row[0]),
            "embedding": list(row[1]),
            "primary_topic": row[2],
            "subtopic": row[3],
            "published_at": row[4],
        }
        for row in rows
    ]


def list_active_issues(*, primary_topic: str, window_days: int) -> list[dict[str, Any]]:
    with db_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                select id, centroid_embedding, content_count
                from issues
                where primary_topic = %s
                  and status in ('ACTIVE', 'COOLING_DOWN')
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
            "content_count": int(row[2] or 0),
        }
        for row in rows
    ]


def assign_content_to_issue(
    *,
    content_id: int,
    issue_id: int,
    similarity: float,
    assignment_version: str,
    update_centroid: bool,
    content_embedding: list[float],
) -> None:
    now = datetime.now(UTC)
    with db_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                update social_contents
                set issue_id = %s,
                    issue_similarity = %s,
                    issue_assignment_status = 'ASSIGNED',
                    issue_assignment_version = %s,
                    cluster_id = null,
                    updated_at = %s
                where id = %s
                  and (issue_id is null or issue_id = %s)
                """,
                (issue_id, similarity, assignment_version, now, content_id, issue_id),
            )
            if cursor.rowcount:
                if update_centroid:
                    cursor.execute(
                        """
                        update issues
                        set centroid_embedding = (
                                select array_agg(((old.value * content_count) + new.value) / (content_count + 1) order by old.idx)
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
                        update issues
                        set last_seen_at = %s,
                            content_count = content_count + 1,
                            updated_at = %s
                        where id = %s
                        """,
                        (now, now, issue_id),
                    )
        connection.commit()


def list_cluster_candidates(*, platform: str, window_days: int, limit_per_topic: int) -> dict[str, list[dict[str, Any]]]:
    with db_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                select c.id, c.embedding, c.caption_clean, e.primary_topic, e.subtopic, coalesce(c.published_at, c.created_at)
                from social_contents c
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
                where c.platform = %s
                  and c.embedding_status = 'COMPLETED'
                  and c.issue_assignment_status = 'PENDING'
                  and c.issue_id is null
                  and c.embedding is not null
                  and coalesce(c.published_at, c.created_at) >= now() - %s::interval
                order by e.primary_topic asc, c.id asc
                """,
                (platform, f"{window_days} days"),
            )
            rows = cursor.fetchall()

    grouped: dict[str, list[dict[str, Any]]] = {}
    for row in rows:
        topic = str(row[3])
        bucket = grouped.setdefault(topic, [])
        if len(bucket) >= limit_per_topic:
            continue
        bucket.append(
            {
                "id": int(row[0]),
                "embedding": list(row[1]),
                "caption_clean": row[2],
                "primary_topic": topic,
                "subtopic": row[4],
                "seen_at": row[5],
            }
        )
    return grouped


def mark_cluster_members(*, cluster_id: str, content_ids: list[int]) -> None:
    if not content_ids:
        return
    with db_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                update social_contents
                set cluster_id = %s,
                    updated_at = now()
                where id = any(%s)
                  and issue_assignment_status = 'PENDING'
                  and issue_id is null
                """,
                (cluster_id, content_ids),
            )
        connection.commit()


def list_pending_clusters(*, platform: str, limit: int) -> list[dict[str, Any]]:
    with db_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                select c.cluster_id, c.id, c.embedding, c.caption_clean, e.primary_topic, e.subtopic
                from social_contents c
                join lateral (
                    select e.primary_topic, e.subtopic
                    from social_content_enrichments e
                    where e.social_content_id = c.id
                      and e.enrichment_status = 'DONE'
                      and e.should_enrich = true
                    order by e.processed_at desc nulls last, e.id desc
                    limit 1
                ) e on true
                where c.platform = %s
                  and c.cluster_id is not null
                  and c.embedding_status = 'COMPLETED'
                  and c.issue_assignment_status = 'PENDING'
                  and c.issue_id is null
                order by c.cluster_id asc, c.id asc
                """,
                (platform,),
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
            }
        )
    return list(grouped.values())


def create_issue_and_assign_cluster(
    *,
    name: str,
    category: str,
    summary: str,
    primary_topic: str,
    subtopic: str | None,
    centroid_embedding: list[float],
    prompt_version: str,
    content_ids: list[int],
    assignment_version: str,
) -> int | None:
    if not content_ids:
        return None
    now = datetime.now(UTC)
    with db_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                insert into issues (
                    name, category, summary, primary_topic, subtopic, centroid_embedding,
                    status, first_seen_at, last_seen_at, content_count, prompt_version,
                    created_at, updated_at
                ) values (
                    %s, %s, %s, %s, %s, %s,
                    'ACTIVE', %s, %s, %s, %s,
                    %s, %s
                )
                returning id
                """,
                (
                    name,
                    category,
                    summary,
                    primary_topic,
                    subtopic,
                    centroid_embedding,
                    now,
                    now,
                    len(content_ids),
                    prompt_version,
                    now,
                    now,
                ),
            )
            row = cursor.fetchone()
            issue_id = int(row[0])
            cursor.execute(
                """
                update social_contents
                set issue_id = %s,
                    issue_assignment_status = 'ASSIGNED',
                    issue_assignment_version = %s,
                    issue_similarity = null,
                    updated_at = %s
                where id = any(%s)
                  and issue_id is null
                  and issue_assignment_status = 'PENDING'
                """,
                (issue_id, assignment_version, now, content_ids),
            )
        connection.commit()
    return issue_id


def mark_cluster_low_confidence(*, content_ids: list[int], assignment_version: str) -> None:
    if not content_ids:
        return
    with db_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                update social_contents
                set issue_assignment_status = 'LOW_CONFIDENCE',
                    issue_assignment_version = %s,
                    updated_at = now()
                where id = any(%s)
                  and issue_id is null
                  and issue_assignment_status = 'PENDING'
                """,
                (assignment_version, content_ids),
            )
        connection.commit()


def update_issue_lifecycle_statuses(*, cooling_down_after_hours: int, close_after_hours: int) -> dict[str, int]:
    with db_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                update issues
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
                update issues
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
