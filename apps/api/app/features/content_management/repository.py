from __future__ import annotations

import json
from datetime import date
from math import ceil
from typing import Any

from app.db import db_connection
from app.features.content_management.comment_word_cloud import build_comment_word_cloud
from app.features.shared.platforms import PlatformName


class SocialContentNotFoundError(Exception):
    pass


def list_classified_social_contents(
    *,
    platform: PlatformName,
    page: int,
    page_size: int,
    published_from: date | None = None,
    published_to: date | None = None,
    should_enrich: bool | None = None,
    skip_reason: str | None = None,
    primary_topic: str | None = None,
    subtopic: str | None = None,
    comment_crawl_enabled: bool | None = None,
    main_entity: str | None = None,
    location: str | None = None,
    keyword: str | None = None,
    author_username: str | None = None,
) -> dict[str, Any]:
    where_sql, params = _build_filter_clause(
        platform=platform,
        published_from=published_from,
        published_to=published_to,
        should_enrich=should_enrich,
        skip_reason=skip_reason,
        primary_topic=primary_topic,
        subtopic=subtopic,
        comment_crawl_enabled=comment_crawl_enabled,
        main_entity=main_entity,
        location=location,
        keyword=keyword,
        author_username=author_username,
    )
    offset = (page - 1) * page_size

    with db_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(f"select count(*) { _base_from_sql() } {where_sql}", params)
            total_items = int(cursor.fetchone()[0] or 0)

            cursor.execute(
                f"""
                select
                    c.id,
                    c.platform,
                    c.author_username,
                    c.caption,
                    c.published_at,
                    e.should_enrich,
                    e.skip_reason,
                    e.primary_topic,
                    e.subtopic,
                    e.main_entity,
                    e.main_event,
                    e.location,
                    e.event_date,
                    e.enrichment_status,
                    ass.issue_id,
                    si.name as issue_name,
                    si.issue_scope,
                    si.status as issue_status,
                    ass.assignment_status,
                    c.comment_count,
                    c.comment_status,
                    coalesce(c.comments_collected_count, 0),
                    c.last_comment_crawled_at,
                    c.next_comment_crawl_at,
                    c.comment_status_reason,
                    coalesce(ta.comments_enabled, false),
                    ta.comments_crawl_mode,
                    ta.comments_min_count,
                    { _comment_crawl_enabled_sql() },
                    coalesce(comment_stats.stored_comment_count, 0),
                    coalesce(comment_stats.analyzed_comment_count, 0)
                { _base_from_sql(include_comment_metrics=True) }
                {where_sql}
                order by c.published_at desc nulls last, c.id desc
                limit %s offset %s
                """,
                [*params, page_size, offset],
            )
            rows = cursor.fetchall()

    return {
        "items": [_row_to_list_item(row) for row in rows],
        "page": page,
        "page_size": page_size,
        "total_items": total_items,
        "total_pages": ceil(total_items / page_size) if total_items else 0,
    }


def get_classified_social_content_detail(
    *,
    content_id: int,
    platform: PlatformName,
) -> dict[str, Any]:
    with db_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                f"""
                select
                    c.id,
                    c.platform,
                    c.author_username,
                    c.caption,
                    c.published_at,
                    e.should_enrich,
                    e.skip_reason,
                    e.primary_topic,
                    e.subtopic,
                    e.main_entity,
                    e.main_event,
                    e.location,
                    e.event_date,
                    e.enrichment_status,
                    ass.issue_id,
                    si.name as issue_name,
                    si.issue_scope,
                    si.status as issue_status,
                    ass.assignment_status,
                    c.content_url,
                    c.content_type,
                    c.media_type,
                    c.media_url,
                    c.like_count,
                    c.comment_count,
                    c.share_count,
                    c.view_count,
                    c.repost_count,
                    e.model_provider,
                    e.model_name,
                    e.prompt_version,
                    e.raw_response,
                    e.error_message,
                    e.processed_at,
                    e.input_token_count,
                    e.output_token_count,
                    to_jsonb(c) -> 'raw_data' as raw_data,
                    c.comment_status,
                    coalesce(c.comments_collected_count, 0),
                    c.last_comment_crawled_at,
                    c.next_comment_crawl_at,
                    c.comment_status_reason,
                    coalesce(ta.comments_enabled, false),
                    ta.comments_crawl_mode,
                    ta.comments_min_count,
                    { _comment_crawl_enabled_sql() },
                    coalesce(comment_stats.stored_comment_count, 0),
                    coalesce(comment_stats.analyzed_comment_count, 0)
                { _base_from_sql(include_comment_metrics=True) }
                where c.platform = %s
                  and c.id = %s
                """,
                (platform, content_id),
            )
            row = cursor.fetchone()

    if row is None:
        raise SocialContentNotFoundError("Konten tidak ditemukan atau belum memiliki hasil klasifikasi AI.")
    return _row_to_detail(row)


def get_social_content_media_url(
    *,
    content_id: int,
    platform: PlatformName,
) -> str | None:
    with db_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                select media_url
                from social_contents
                where platform = %s
                  and id = %s
                """,
                (platform, content_id),
            )
            row = cursor.fetchone()

    if row is None:
        raise SocialContentNotFoundError("Konten tidak ditemukan.")
    media_url = str(row[0] or "").strip()
    return media_url or None


def list_content_comments(
    *,
    content_id: int,
    platform: PlatformName,
    page: int,
    page_size: int,
    cluster_label: int | None = None,
    clustering_version: str | None = None,
    source_signature: str | None = None,
) -> dict[str, Any]:
    offset = (page - 1) * page_size
    cluster_join_sql = _comment_cluster_join_sql(cluster_label=cluster_label)
    cluster_where_sql = _comment_cluster_where_sql(cluster_label=cluster_label)
    cluster_params = [clustering_version, source_signature] if cluster_label is not None else []
    with db_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                f"""
                select count(*)
                from social_comments sc
                {cluster_join_sql}
                where sc.content_id = %s
                  and sc.platform = %s
                  and sc.comment_text is not null
                  and btrim(sc.comment_text) <> ''
                  {cluster_where_sql}
                """,
                (*cluster_params, content_id, platform, *([cluster_label] if cluster_label is not None else [])),
            )
            total_items = int(cursor.fetchone()[0] or 0)

            cursor.execute(
                f"""
                select
                    sc.id,
                    sc.content_id,
                    sc.username,
                    sc.comment_text,
                    sc.like_count,
                    sc.reply_count,
                    sc.commented_at,
                    sce.sentiment,
                    sce.sentiment_score,
                    coalesce(sce.sentiment_status, 'PENDING') as sentiment_status,
                    sce.sentiment_error_message,
                    sce.emotion,
                    sce.emotion_score,
                    coalesce(sce.emotion_status, 'PENDING') as emotion_status,
                    sce.emotion_error_message,
                    coalesce(sce.embedding_status, 'PENDING') as embedding_status,
                    sce.embedding_error_message,
                    sce.enrichment_version,
                    sce.processed_at,
                    sce.updated_at
                from social_comments sc
                {cluster_join_sql}
                left join social_comment_enrichments sce
                  on sce.comment_id = sc.id
                where sc.content_id = %s
                  and sc.platform = %s
                  and sc.comment_text is not null
                  and btrim(sc.comment_text) <> ''
                  {cluster_where_sql}
                order by sc.commented_at desc nulls last, sc.id desc
                limit %s offset %s
                """,
                (
                    *cluster_params,
                    content_id,
                    platform,
                    *([cluster_label] if cluster_label is not None else []),
                    page_size,
                    offset,
                ),
            )
            rows = cursor.fetchall()

    return {
        "items": [_row_to_comment_item(row) for row in rows],
        "page": page,
        "page_size": page_size,
        "total_items": total_items,
        "total_pages": ceil(total_items / page_size) if total_items else 0,
    }


def get_content_comment_analysis(
    *,
    content_id: int,
    platform: PlatformName,
    word_cloud_source_limit: int = 1000,
) -> dict[str, Any]:
    with db_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                select
                    count(*)::integer as total_comments,
                    count(*) filter (
                        where (
                            sce.sentiment_status = 'DONE'
                            and sce.sentiment is not null
                        ) or (
                            sce.emotion_status = 'DONE'
                            and sce.emotion is not null
                        )
                    )::integer as analyzed_comments,
                    exists (
                        select 1
                        from social_comments embedding_comment
                        join social_comment_enrichments embedding_enrichment
                          on embedding_enrichment.comment_id = embedding_comment.id
                        where embedding_comment.content_id = %s
                          and embedding_comment.platform = %s
                          and embedding_comment.comment_text is not null
                          and btrim(embedding_comment.comment_text) <> ''
                          and embedding_enrichment.embedding_status = 'DONE'
                          and embedding_enrichment.embedding is not null
                        limit 1
                    ) as comment_embeddings_available
                from social_comments sc
                left join social_comment_enrichments sce
                  on sce.comment_id = sc.id
                where sc.content_id = %s
                  and sc.platform = %s
                  and sc.comment_text is not null
                  and btrim(sc.comment_text) <> ''
                """,
                (content_id, platform, content_id, platform),
            )
            summary_row = cursor.fetchone()
            total_comments = int(summary_row[0] or 0) if summary_row else 0
            analyzed_comments = int(summary_row[1] or 0) if summary_row else 0
            comment_embeddings_available = bool(summary_row[2]) if summary_row else False

            cursor.execute(
                """
                select
                    sce.sentiment,
                    count(*)::integer as count
                from social_comments sc
                join social_comment_enrichments sce
                  on sce.comment_id = sc.id
                where sc.content_id = %s
                  and sc.platform = %s
                  and sc.comment_text is not null
                  and btrim(sc.comment_text) <> ''
                  and sce.sentiment_status = 'DONE'
                  and sce.sentiment is not null
                group by sce.sentiment
                order by case sce.sentiment
                    when 'POSITIVE' then 1
                    when 'NEGATIVE' then 2
                    when 'NEUTRAL' then 3
                    else 4
                end, sce.sentiment
                """,
                (content_id, platform),
            )
            sentiment_rows = cursor.fetchall()

            cursor.execute(
                """
                select
                    sce.emotion,
                    count(*)::integer as count
                from social_comments sc
                join social_comment_enrichments sce
                  on sce.comment_id = sc.id
                where sc.content_id = %s
                  and sc.platform = %s
                  and sc.comment_text is not null
                  and btrim(sc.comment_text) <> ''
                  and sce.emotion_status = 'DONE'
                  and sce.emotion is not null
                group by sce.emotion
                order by count(*) desc, sce.emotion
                """,
                (content_id, platform),
            )
            emotion_rows = cursor.fetchall()

            cursor.execute(
                """
                select
                    sc.id,
                    sc.username,
                    sc.comment_text,
                    sc.like_count,
                    sce.sentiment,
                    sce.emotion
                from social_comments sc
                join social_comment_enrichments sce
                  on sce.comment_id = sc.id
                where sc.content_id = %s
                  and sc.platform = %s
                  and sc.comment_text is not null
                  and btrim(sc.comment_text) <> ''
                  and (
                    (
                        sce.sentiment_status = 'DONE'
                        and sce.sentiment is not null
                    ) or (
                        sce.emotion_status = 'DONE'
                        and sce.emotion is not null
                    )
                  )
                order by coalesce(sc.like_count, 0) desc, sc.id desc
                limit 5
                """,
                (content_id, platform),
            )
            top_comment_rows = cursor.fetchall()

            cursor.execute(
                """
                select sc.comment_text
                from social_comments sc
                where sc.content_id = %s
                  and sc.platform = %s
                  and sc.comment_text is not null
                  and btrim(sc.comment_text) <> ''
                order by sc.id desc
                limit %s
                """,
                (content_id, platform, word_cloud_source_limit),
            )
            word_cloud_rows = cursor.fetchall()

    return {
        "total_comments": total_comments,
        "analyzed_comments": analyzed_comments,
        "sentiment_distribution": _rows_to_distribution(sentiment_rows, denominator=analyzed_comments),
        "emotion_distribution": _rows_to_distribution(emotion_rows, denominator=analyzed_comments),
        "dominant_emotion": emotion_rows[0][0] if emotion_rows else None,
        "top_comments": [_row_to_comment_analysis_top_comment(row) for row in top_comment_rows],
        "clusters": [],
        "cluster_summary": {},
        "cluster_groups": [],
        "word_cloud": build_comment_word_cloud(row[0] for row in word_cloud_rows),
        "comment_embeddings_available": comment_embeddings_available,
    }


def get_content_comment_word_cloud(
    *,
    content_id: int,
    platform: PlatformName,
    limit: int = 40,
    source_limit: int = 1000,
) -> list[dict[str, int]]:
    with db_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                select sc.comment_text
                from social_comments sc
                where sc.content_id = %s
                  and sc.platform = %s
                  and sc.comment_text is not null
                  and btrim(sc.comment_text) <> ''
                order by sc.id desc
                limit %s
                """,
                (content_id, platform, source_limit),
            )
            rows = cursor.fetchall()

    return build_comment_word_cloud((row[0] for row in rows), limit=limit)


def get_comment_clustering_source_snapshot(*, content_id: int, platform: PlatformName) -> dict[str, Any]:
    with db_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                with valid_embeddings as (
                    select
                        sc.id,
                        sce.updated_at,
                        cardinality(sce.embedding) as embedding_dimension
                    from social_comments sc
                    join social_comment_enrichments sce
                      on sce.comment_id = sc.id
                    where sc.content_id = %s
                      and sc.platform = %s
                      and sc.comment_text is not null
                      and btrim(sc.comment_text) <> ''
                      and sce.embedding_status = 'DONE'
                      and sce.embedding is not null
                      and cardinality(sce.embedding) > 0
                )
                select
                    count(*)::integer,
                    min(embedding_dimension)::integer,
                    max(embedding_dimension)::integer,
                    max(updated_at),
                    md5(coalesce(
                        string_agg(
                            id::text || ':' ||
                            coalesce(extract(epoch from updated_at)::text, '') || ':' ||
                            embedding_dimension::text,
                            ','
                            order by id
                        ),
                        'empty'
                    ))
                from valid_embeddings
                """,
                (content_id, platform),
            )
            row = cursor.fetchone()

    valid_embedding_count = int(row[0] or 0) if row else 0
    min_dimension = int(row[1]) if row and row[1] is not None else None
    max_dimension = int(row[2]) if row and row[2] is not None else None
    return {
        "valid_embedding_count": valid_embedding_count,
        "embedding_dimension": min_dimension if min_dimension == max_dimension else None,
        "min_embedding_dimension": min_dimension,
        "max_embedding_dimension": max_dimension,
        "latest_embedding_updated_at": row[3] if row else None,
        "source_signature": row[4] if row else "empty",
    }


def list_comment_clustering_candidates(
    *,
    content_id: int,
    platform: PlatformName,
    limit: int = 1000,
) -> list[dict[str, Any]]:
    with db_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                select
                    sc.id,
                    sc.username,
                    sc.comment_text,
                    sc.like_count,
                    sce.sentiment,
                    sce.emotion,
                    sce.embedding,
                    sce.updated_at
                from social_comments sc
                join social_comment_enrichments sce
                  on sce.comment_id = sc.id
                where sc.content_id = %s
                  and sc.platform = %s
                  and sc.comment_text is not null
                  and btrim(sc.comment_text) <> ''
                  and sce.embedding_status = 'DONE'
                  and sce.embedding is not null
                  and cardinality(sce.embedding) > 0
                order by sc.id
                limit %s
                """,
                (content_id, platform, limit),
            )
            rows = cursor.fetchall()

    return [_row_to_comment_clustering_candidate(row) for row in rows]


def get_cached_comment_cluster_result(
    *,
    content_id: int,
    platform: PlatformName,
    clustering_version: str,
    source_signature: str,
    point_limit: int = 1000,
) -> dict[str, Any] | None:
    with db_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                select
                    id,
                    cluster_count,
                    clustered_comments,
                    noise_comments,
                    valid_embedding_count,
                    embedding_dimension,
                    cluster_groups
                from social_comment_cluster_runs
                where content_id = %s
                  and platform = %s
                  and clustering_version = %s
                  and source_signature = %s
                  and status = 'SUCCEEDED'
                order by updated_at desc, id desc
                limit 1
                """,
                (content_id, platform, clustering_version, source_signature),
            )
            run_row = cursor.fetchone()
            if run_row is None:
                return None

            cursor.execute(
                """
                select
                    p.comment_id,
                    sc.username,
                    sc.comment_text,
                    sc.like_count,
                    sce.sentiment,
                    sce.emotion,
                    p.cluster_label,
                    p.x,
                    p.y
                from social_comment_cluster_points p
                join social_comments sc
                  on sc.id = p.comment_id
                left join social_comment_enrichments sce
                  on sce.comment_id = sc.id
                where p.run_id = %s
                order by p.cluster_label, p.comment_id
                limit %s
                """,
                (int(run_row[0]), point_limit),
            )
            point_rows = cursor.fetchall()

    return {
        "cluster_summary": {
            "cluster_count": int(run_row[1] or 0),
            "clustered_comments": int(run_row[2] or 0),
            "noise_comments": int(run_row[3] or 0),
            "unclustered_comments": int(run_row[3] or 0),
            "unclustered_percentage": _percentage(int(run_row[3] or 0), int(run_row[4] or 0)),
        },
        "valid_embedding_count": int(run_row[4] or 0),
        "embedding_dimension": int(run_row[5]) if run_row[5] is not None else None,
        "cluster_groups": _json_list(run_row[6]),
        "clusters": [_row_to_comment_cluster_point(row) for row in point_rows],
    }


def save_comment_cluster_result(
    *,
    content_id: int,
    platform: PlatformName,
    clustering_version: str,
    source_signature: str,
    valid_embedding_count: int,
    embedding_dimension: int | None,
    cluster_summary: dict[str, int],
    cluster_groups: list[dict[str, Any]],
    points: list[dict[str, Any]],
) -> None:
    with db_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                insert into social_comment_cluster_runs (
                    content_id,
                    platform,
                    clustering_version,
                    source_signature,
                    valid_embedding_count,
                    embedding_dimension,
                    cluster_count,
                    clustered_comments,
                    noise_comments,
                    cluster_groups,
                    status,
                    error_message,
                    created_at,
                    updated_at
                )
                values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s::jsonb, 'SUCCEEDED', null, now(), now())
                on conflict (content_id, clustering_version, source_signature)
                do update set
                    platform = excluded.platform,
                    valid_embedding_count = excluded.valid_embedding_count,
                    embedding_dimension = excluded.embedding_dimension,
                    cluster_count = excluded.cluster_count,
                    clustered_comments = excluded.clustered_comments,
                    noise_comments = excluded.noise_comments,
                    cluster_groups = excluded.cluster_groups,
                    status = 'SUCCEEDED',
                    error_message = null,
                    updated_at = now()
                returning id
                """,
                (
                    content_id,
                    platform,
                    clustering_version,
                    source_signature,
                    valid_embedding_count,
                    embedding_dimension,
                    int(cluster_summary.get("cluster_count", 0)),
                    int(cluster_summary.get("clustered_comments", 0)),
                    int(cluster_summary.get("noise_comments", 0)),
                    json.dumps(cluster_groups, ensure_ascii=False),
                ),
            )
            run_id = int(cursor.fetchone()[0])
            cursor.execute("delete from social_comment_cluster_points where run_id = %s", (run_id,))
            if points:
                cursor.executemany(
                    """
                    insert into social_comment_cluster_points (
                        run_id,
                        content_id,
                        comment_id,
                        cluster_label,
                        x,
                        y,
                        created_at
                    )
                    values (%s, %s, %s, %s, %s, %s, now())
                    on conflict (run_id, comment_id)
                    do update set
                        cluster_label = excluded.cluster_label,
                        x = excluded.x,
                        y = excluded.y
                    """,
                    [
                        (
                            run_id,
                            content_id,
                            int(point["comment_id"]),
                            int(point["cluster_label"]),
                            float(point["x"]),
                            float(point["y"]),
                        )
                        for point in points
                    ],
                )
        connection.commit()


def _base_from_sql(*, include_comment_metrics: bool = False) -> str:
    comment_metrics_sql = (
        """
    left join lateral (
        select
            count(*)::integer as stored_comment_count,
            count(*) filter (
                where sce.sentiment_status = 'DONE'
                   or sce.emotion_status = 'DONE'
            )::integer as analyzed_comment_count
        from social_comments sc
        left join social_comment_enrichments sce
          on sce.comment_id = sc.id
        where sc.content_id = c.id
          and sc.platform = c.platform
          and sc.comment_text is not null
          and btrim(sc.comment_text) <> ''
    ) comment_stats on true
    """
        if include_comment_metrics
        else ""
    )
    return f"""
    from social_contents c
    join lateral (
        select
            e.social_content_id,
            e.should_enrich,
            e.skip_reason,
            e.primary_topic,
            e.subtopic,
            e.main_entity,
            e.main_event,
            e.location,
            e.event_date,
            e.enrichment_status,
            to_jsonb(e) ->> 'raw_response' as raw_response,
            e.error_message,
            e.processed_at,
            e.input_token_count,
            e.output_token_count,
            cfg.model_provider,
            cfg.model_name,
            cfg.prompt_version,
            e.updated_at,
            e.id
        from social_content_enrichments e
        join content_enrichment_configs cfg on cfg.id = e.config_id
        where e.social_content_id = c.id
        order by e.updated_at desc, e.id desc
        limit 1
    ) e on true
    left join lateral (
        select
            a.social_content_id,
            a.issue_id,
            a.assignment_status,
            a.updated_at,
            a.id
        from social_content_issue_assignments a
        where a.social_content_id = c.id
        order by a.updated_at desc, a.id desc
        limit 1
    ) ass on true
    left join social_issues si
      on si.id = ass.issue_id
     and si.status <> 'DELETED'
    left join social_target_accounts ta
      on ta.id = c.target_account_id
     and ta.platform = c.platform
    {comment_metrics_sql}
    """


def _comment_crawl_enabled_sql() -> str:
    return """
                    (
                        ta.id is not null
                        and coalesce(ta.comments_enabled, true)
                        and coalesce(c.comment_count, 0) > 0
                        and (
                            coalesce(ta.comments_crawl_mode, 'MIN_COMMENT_COUNT') <> 'MIN_COMMENT_COUNT'
                            or coalesce(c.comment_count, 0) >= coalesce(ta.comments_min_count, 500)
                        )
                    )
                    """


def _comment_cluster_join_sql(*, cluster_label: int | None) -> str:
    if cluster_label is None:
        return ""
    return """
                join social_comment_cluster_runs ccr
                  on ccr.content_id = sc.content_id
                 and ccr.platform = sc.platform
                 and ccr.clustering_version = %s
                 and ccr.source_signature = %s
                 and ccr.status = 'SUCCEEDED'
                join social_comment_cluster_points ccp
                  on ccp.run_id = ccr.id
                 and ccp.comment_id = sc.id
                """


def _comment_cluster_where_sql(*, cluster_label: int | None) -> str:
    if cluster_label is None:
        return ""
    return "and ccp.cluster_label = %s"


def _build_filter_clause(
    *,
    platform: PlatformName,
    published_from: date | None,
    published_to: date | None,
    should_enrich: bool | None,
    skip_reason: str | None,
    primary_topic: str | None,
    subtopic: str | None,
    comment_crawl_enabled: bool | None,
    main_entity: str | None,
    location: str | None,
    keyword: str | None,
    author_username: str | None,
) -> tuple[str, list[Any]]:
    clauses = ["c.platform = %s"]
    params: list[Any] = [platform]

    if published_from is not None:
        clauses.append("c.published_at >= %s::date")
        params.append(published_from)
    if published_to is not None:
        clauses.append("c.published_at < (%s::date + interval '1 day')")
        params.append(published_to)
    if should_enrich is not None:
        clauses.append("e.should_enrich = %s")
        params.append(should_enrich)
    if skip_reason:
        clauses.append("e.skip_reason = %s")
        params.append(skip_reason)
    if primary_topic:
        clauses.append("e.primary_topic = %s")
        params.append(primary_topic)
    if subtopic:
        clauses.append("e.subtopic = %s")
        params.append(subtopic)
    if comment_crawl_enabled is not None:
        clauses.append(f"{_comment_crawl_enabled_sql()} = %s")
        params.append(comment_crawl_enabled)
    if main_entity:
        clauses.append("e.main_entity = %s")
        params.append(main_entity)
    if location:
        clauses.append("e.location = %s")
        params.append(location)
    if keyword:
        keyword_param = f"%{keyword.strip()}%"
        clauses.append("(c.caption ilike %s or c.caption_clean ilike %s)")
        params.extend([keyword_param, keyword_param])
    if author_username:
        cleaned_author = author_username.strip().lstrip("@")
        if cleaned_author.lower() in {"tidak diketahui", "unknown source"}:
            clauses.append("nullif(trim(c.author_username), '') is null")
        else:
            clauses.append("lower(nullif(trim(c.author_username), '')) = lower(%s)")
            params.append(cleaned_author)

    return f"where {' and '.join(clauses)}", params


def _row_to_list_item(row: tuple[Any, ...]) -> dict[str, Any]:
    comment_crawl_enabled = bool(row[28])
    stored_comment_count = int(row[29] or 0)
    analyzed_comment_count = int(row[30] or 0)
    return {
        "id": int(row[0]),
        "platform": row[1],
        "author_username": row[2],
        "caption": row[3],
        "published_at": row[4],
        "should_enrich": row[5],
        "skip_reason": row[6],
        "primary_topic": row[7],
        "subtopic": row[8],
        "main_entity": row[9],
        "main_event": row[10],
        "location": row[11],
        "event_date": row[12],
        "enrichment_status": row[13],
        "issue_id": row[14],
        "issue_name": row[15],
        "issue_scope": row[16],
        "issue_status": row[17],
        "issue_assignment_status": row[18],
        "comment_count": row[19],
        "comment_crawl_status": row[20],
        "comments_collected_count": int(row[21] or 0),
        "last_comment_crawled_at": row[22],
        "next_comment_crawl_at": row[23],
        "comment_status_reason": row[24],
        "target_comments_enabled": row[25],
        "target_comments_crawl_mode": row[26],
        "target_comments_min_count": row[27],
        "comment_crawl_enabled": comment_crawl_enabled,
        "stored_comment_count": stored_comment_count,
        "analyzed_comment_count": analyzed_comment_count,
        "comment_enrichment_status": _comment_enrichment_status(
            comment_crawl_enabled=comment_crawl_enabled,
            stored_comment_count=stored_comment_count,
            analyzed_comment_count=analyzed_comment_count,
        ),
    }


def _row_to_detail(row: tuple[Any, ...]) -> dict[str, Any]:
    item = _row_to_list_item(
        (
            *row[:19],
            row[24],
            row[37],
            row[38],
            row[39],
            row[40],
            row[41],
            row[42],
            row[43],
            row[44],
            row[45],
            row[46],
            row[47],
        )
    )
    item.update(
        {
            "content_url": row[19],
            "content_type": row[20],
            "media_type": row[21],
            "media_url": row[22],
            "like_count": row[23],
            "comment_count": row[24],
            "share_count": row[25],
            "view_count": row[26],
            "repost_count": row[27],
            "model_provider": row[28],
            "model_name": row[29],
            "prompt_version": row[30],
            "raw_response": row[31],
            "error_message": row[32],
            "processed_at": row[33],
            "input_token_count": row[34],
            "output_token_count": row[35],
            "raw_data": row[36],
        }
    )
    return item


def _comment_enrichment_status(
    *,
    comment_crawl_enabled: bool,
    stored_comment_count: int,
    analyzed_comment_count: int,
) -> str:
    if stored_comment_count <= 0:
        return "NOT_CRAWLED" if comment_crawl_enabled else "DISABLED"
    if analyzed_comment_count <= 0:
        return "PENDING"
    if analyzed_comment_count < stored_comment_count:
        return "PARTIAL"
    return "DONE"


def _row_to_comment_item(row: tuple[Any, ...]) -> dict[str, Any]:
    return {
        "id": int(row[0]),
        "content_id": int(row[1]),
        "username": row[2],
        "comment_text": row[3],
        "like_count": row[4],
        "reply_count": row[5],
        "commented_at": row[6],
        "sentiment": row[7],
        "sentiment_score": float(row[8]) if row[8] is not None else None,
        "sentiment_status": row[9],
        "sentiment_error_message": row[10],
        "emotion": row[11],
        "emotion_score": float(row[12]) if row[12] is not None else None,
        "emotion_status": row[13],
        "emotion_error_message": row[14],
        "embedding_status": row[15],
        "embedding_error_message": row[16],
        "enrichment_version": row[17],
        "processed_at": row[18],
        "updated_at": row[19],
    }


def _rows_to_distribution(rows: list[tuple[Any, ...]], *, denominator: int) -> list[dict[str, Any]]:
    return [
        {
            "label": row[0],
            "count": int(row[1] or 0),
            "percentage": round((int(row[1] or 0) / denominator) * 100, 2) if denominator else 0.0,
        }
        for row in rows
    ]


def _row_to_comment_analysis_top_comment(row: tuple[Any, ...]) -> dict[str, Any]:
    return {
        "id": int(row[0]),
        "username": row[1],
        "comment_text": row[2],
        "like_count": row[3],
        "sentiment": row[4],
        "emotion": row[5],
    }


def _row_to_comment_clustering_candidate(row: tuple[Any, ...]) -> dict[str, Any]:
    return {
        "comment_id": int(row[0]),
        "username": row[1],
        "comment": row[2],
        "like_count": row[3],
        "sentiment": row[4],
        "emotion": row[5],
        "embedding": row[6],
        "embedding_updated_at": row[7],
    }


def _row_to_comment_cluster_point(row: tuple[Any, ...]) -> dict[str, Any]:
    return {
        "comment_id": int(row[0]),
        "username": row[1],
        "comment": row[2],
        "like_count": row[3],
        "sentiment": row[4],
        "emotion": row[5],
        "cluster_label": int(row[6]),
        "x": float(row[7]),
        "y": float(row[8]),
    }


def _percentage(numerator: int, denominator: int) -> float:
    return round((numerator / denominator) * 100, 2) if denominator else 0.0


def _json_list(value: Any) -> list[dict[str, Any]]:
    if value is None:
        return []
    if isinstance(value, str):
        parsed = json.loads(value)
        return parsed if isinstance(parsed, list) else []
    return value if isinstance(value, list) else []
