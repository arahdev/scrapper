from __future__ import annotations

from datetime import date
from math import ceil
from typing import Any

from app.db import db_connection
from app.features.analytics.repository import _filtered_cte
from app.features.analytics.schemas import AnalyticsFilters
from app.features.conversations.polarization import MIN_POLARIZATION_SAMPLE, MIN_SENTIMENT_SAMPLE

ANALYZED_COMMENT_CONDITION = "(sce.sentiment_status = 'DONE' or sce.emotion_status = 'DONE')"
VALID_COMMENT_CONDITION = "sc.comment_text is not null and btrim(sc.comment_text) <> ''"
NO_FASTEST_SHIFT_REASON = (
    "Fastest sentiment shift membutuhkan comment timestamp dan minimal sample sentiment valid "
    "pada window pembanding."
)


def get_conversation_summary(filters: AnalyticsFilters) -> dict[str, Any]:
    cte, params = _conversation_comments_cte(filters)
    with db_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                cte
                + """
                select
                    count(*)::integer as comments_analyzed,
                    count(distinct content_id)::integer as contents_analyzed,
                    count(*) filter (
                        where sentiment_status = 'DONE'
                          and sentiment = 'NEGATIVE'
                    )::integer as negative_comments,
                    count(*) filter (
                        where sentiment_status = 'DONE'
                          and sentiment is not null
                    )::integer as valid_sentiment_comments
                from analyzed_comments
                """,
                params,
            )
            summary_row = cursor.fetchone() or (0, 0, 0, 0)

            cursor.execute(
                cte
                + """
                select emotion, count(*)::integer
                from analyzed_comments
                where emotion_status = 'DONE'
                  and emotion is not null
                group by emotion
                order by count(*) desc, emotion asc
                limit 1
                """,
                params,
            )
            emotion_row = cursor.fetchone()

    negative_comments = int(summary_row[2] or 0)
    valid_sentiment_comments = int(summary_row[3] or 0)
    return {
        "comments_analyzed": int(summary_row[0] or 0),
        "contents_analyzed": int(summary_row[1] or 0),
        "negative_sentiment_percentage": _percentage(negative_comments, valid_sentiment_comments),
        "dominant_emotion": emotion_row[0] if emotion_row else None,
    }


def get_sentiment_distribution(filters: AnalyticsFilters) -> list[dict[str, Any]]:
    cte, params = _conversation_comments_cte(filters)
    with db_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                cte
                + """
                select sentiment, count(*)::integer
                from analyzed_comments
                where sentiment_status = 'DONE'
                  and sentiment is not null
                group by sentiment
                order by case sentiment
                    when 'POSITIVE' then 1
                    when 'NEGATIVE' then 2
                    when 'NEUTRAL' then 3
                    else 4
                end, sentiment
                """,
                params,
            )
            rows = cursor.fetchall()
    return _rows_to_distribution(rows)


def get_emotion_distribution(filters: AnalyticsFilters) -> list[dict[str, Any]]:
    cte, params = _conversation_comments_cte(filters)
    with db_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                cte
                + """
                select emotion, count(*)::integer
                from analyzed_comments
                where emotion_status = 'DONE'
                  and emotion is not null
                group by emotion
                order by count(*) desc, emotion asc
                """,
                params,
            )
            rows = cursor.fetchall()
    return _rows_to_distribution(rows)


def get_sentiment_trend(filters: AnalyticsFilters) -> list[dict[str, Any]]:
    cte, params = _conversation_comments_cte(filters, require_comment_timestamp=True)
    with db_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                cte
                + """
                select
                    commented_day,
                    count(*) filter (where sentiment_status = 'DONE' and sentiment = 'POSITIVE')::integer as positive,
                    count(*) filter (where sentiment_status = 'DONE' and sentiment = 'NEGATIVE')::integer as negative,
                    count(*) filter (where sentiment_status = 'DONE' and sentiment = 'NEUTRAL')::integer as neutral
                from analyzed_comments
                where sentiment_status = 'DONE'
                  and sentiment is not null
                group by commented_day
                order by commented_day
                """,
                params,
            )
            rows = cursor.fetchall()
    return [
        {
            "date": row[0],
            "positive": int(row[1] or 0),
            "negative": int(row[2] or 0),
            "neutral": int(row[3] or 0),
            "positive_percentage": _percentage(int(row[1] or 0), int(row[1] or 0) + int(row[2] or 0) + int(row[3] or 0)),
            "negative_percentage": _percentage(int(row[2] or 0), int(row[1] or 0) + int(row[2] or 0) + int(row[3] or 0)),
            "neutral_percentage": _percentage(int(row[3] or 0), int(row[1] or 0) + int(row[2] or 0) + int(row[3] or 0)),
        }
        for row in rows
    ]


def list_conversations(
    filters: AnalyticsFilters,
    *,
    page: int,
    page_size: int,
    sort: str,
) -> dict[str, Any]:
    offset = (page - 1) * page_size
    order_by = _conversation_order_by(sort)
    cte, params = _conversation_metrics_cte(filters)
    with db_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                cte
                + """
                select count(*)::integer
                from content_metrics
                where analyzed_comments > 0
                """,
                params,
            )
            total_items = int((cursor.fetchone() or (0,))[0] or 0)

            cursor.execute(
                cte
                + f"""
                select
                    content_id,
                    source,
                    platform,
                    published_at,
                    text_preview,
                    content_url,
                    analyzed_comments,
                    positive_count,
                    negative_count,
                    neutral_count,
                    dominant_emotion,
                    cluster_count
                from content_metrics
                where analyzed_comments > 0
                order by {order_by}
                limit %s offset %s
                """,
                [*params, page_size, offset],
            )
            rows = cursor.fetchall()

    return {
        "items": [_conversation_item_from_row(row) for row in rows],
        "page": page,
        "page_size": page_size,
        "total_items": total_items,
        "total_pages": ceil(total_items / page_size) if total_items else 0,
    }


def get_highlight_conversation(filters: AnalyticsFilters, *, sort: str) -> dict[str, Any] | None:
    order_by = _conversation_order_by(sort, highlights=True)
    cte, params = _conversation_metrics_cte(filters)
    sample_clause = ""
    if sort in {"most_negative", "most_positive"}:
        sample_clause = f"and valid_sentiment_comments >= {MIN_SENTIMENT_SAMPLE}"
    if sort == "most_polarized":
        sample_clause = f"and valid_sentiment_comments >= {MIN_POLARIZATION_SAMPLE}"

    with db_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                cte
                + f"""
                select
                    content_id,
                    source,
                    platform,
                    published_at,
                    text_preview,
                    content_url,
                    analyzed_comments,
                    positive_count,
                    negative_count,
                    neutral_count,
                    dominant_emotion,
                    cluster_count
                from content_metrics
                where analyzed_comments > 0
                  {sample_clause}
                order by {order_by}
                limit 1
                """,
                params,
            )
            row = cursor.fetchone()
    return _conversation_item_from_row(row) if row else None


def get_fastest_sentiment_shift(filters: AnalyticsFilters) -> dict[str, Any]:
    days = (filters.date_to - filters.date_from).days + 1
    midpoint = filters.date_from.toordinal() + max(1, days // 2)
    current_start = date.fromordinal(midpoint)

    cte, params = _conversation_comments_cte(filters, require_comment_timestamp=True)
    with db_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                cte
                + """
                select
                    content_id,
                    platform,
                    source,
                    text_preview,
                    count(*) filter (
                        where commented_day < %s::date
                          and sentiment_status = 'DONE'
                          and sentiment is not null
                    )::integer as previous_valid,
                    count(*) filter (
                        where commented_day < %s::date
                          and sentiment_status = 'DONE'
                          and sentiment = 'NEGATIVE'
                    )::integer as previous_negative,
                    count(*) filter (
                        where commented_day >= %s::date
                          and sentiment_status = 'DONE'
                          and sentiment is not null
                    )::integer as current_valid,
                    count(*) filter (
                        where commented_day >= %s::date
                          and sentiment_status = 'DONE'
                          and sentiment = 'NEGATIVE'
                    )::integer as current_negative
                from analyzed_comments
                where sentiment_status = 'DONE'
                  and sentiment is not null
                group by content_id, platform, source, text_preview
                having count(*) filter (
                        where commented_day < %s::date
                          and sentiment_status = 'DONE'
                          and sentiment is not null
                    ) >= %s
                   and count(*) filter (
                        where commented_day >= %s::date
                          and sentiment_status = 'DONE'
                          and sentiment is not null
                    ) >= %s
                order by (
                    (
                        count(*) filter (
                            where commented_day >= %s::date
                              and sentiment_status = 'DONE'
                              and sentiment = 'NEGATIVE'
                        )::float
                        / nullif(count(*) filter (
                            where commented_day >= %s::date
                              and sentiment_status = 'DONE'
                              and sentiment is not null
                        ), 0)
                    )
                    -
                    (
                        count(*) filter (
                            where commented_day < %s::date
                              and sentiment_status = 'DONE'
                              and sentiment = 'NEGATIVE'
                        )::float
                        / nullif(count(*) filter (
                            where commented_day < %s::date
                              and sentiment_status = 'DONE'
                              and sentiment is not null
                        ), 0)
                    )
                ) desc nulls last
                limit 1
                """,
                [
                    *params,
                    current_start,
                    current_start,
                    current_start,
                    current_start,
                    current_start,
                    MIN_SENTIMENT_SAMPLE,
                    current_start,
                    MIN_SENTIMENT_SAMPLE,
                    current_start,
                    current_start,
                    current_start,
                    current_start,
                ],
            )
            row = cursor.fetchone()

    if row is None:
        return {"available": False, "reason": NO_FASTEST_SHIFT_REASON}

    previous_percentage = _percentage(int(row[5] or 0), int(row[4] or 0))
    current_percentage = _percentage(int(row[7] or 0), int(row[6] or 0))
    delta_points = round(current_percentage - previous_percentage, 2)
    if delta_points <= 0:
        return {"available": False, "reason": NO_FASTEST_SHIFT_REASON}
    return {
        "available": True,
        "reason": None,
        "content_id": int(row[0]),
        "platform": row[1],
        "source": row[2],
        "text_preview": row[3],
        "previous_negative_percentage": previous_percentage,
        "current_negative_percentage": current_percentage,
        "delta_points": delta_points,
    }


def _conversation_metrics_cte(filters: AnalyticsFilters) -> tuple[str, list[Any]]:
    filtered_cte, params = _filtered_cte(filters, name="filtered_content")
    return (
        filtered_cte
        + f"""
        , analyzed_comments as (
            select
                f.id as content_id,
                f.platform,
                f.author_username as source,
                f.published_at,
                left(nullif(btrim(coalesce(f.caption, '')), ''), 220) as text_preview,
                f.content_url,
                sc.id as comment_id,
                sce.sentiment,
                sce.sentiment_status,
                sce.emotion,
                sce.emotion_status
            from filtered_content f
            join social_comments sc
              on sc.content_id = f.id
             and sc.platform = f.platform
            join social_comment_enrichments sce
              on sce.comment_id = sc.id
            where {VALID_COMMENT_CONDITION}
              and {ANALYZED_COMMENT_CONDITION}
        ),
        emotion_counts as (
            select
                content_id,
                emotion,
                count(*)::integer as emotion_count,
                row_number() over (
                    partition by content_id
                    order by count(*) desc, emotion asc
                ) as rn
            from analyzed_comments
            where emotion_status = 'DONE'
              and emotion is not null
            group by content_id, emotion
        ),
        latest_cluster_runs as (
            select distinct on (content_id, platform)
                content_id,
                platform,
                cluster_count
            from social_comment_cluster_runs
            where status = 'SUCCEEDED'
            order by content_id, platform, updated_at desc, id desc
        ),
        content_metrics as (
            select
                ac.content_id,
                max(ac.source) as source,
                max(ac.platform)::varchar as platform,
                max(ac.published_at) as published_at,
                max(ac.text_preview) as text_preview,
                max(ac.content_url) as content_url,
                count(distinct ac.comment_id)::integer as analyzed_comments,
                count(*) filter (where ac.sentiment_status = 'DONE' and ac.sentiment = 'POSITIVE')::integer as positive_count,
                count(*) filter (where ac.sentiment_status = 'DONE' and ac.sentiment = 'NEGATIVE')::integer as negative_count,
                count(*) filter (where ac.sentiment_status = 'DONE' and ac.sentiment = 'NEUTRAL')::integer as neutral_count,
                count(*) filter (where ac.sentiment_status = 'DONE' and ac.sentiment is not null)::integer as valid_sentiment_comments,
                ec.emotion as dominant_emotion,
                lcr.cluster_count
            from analyzed_comments ac
            left join emotion_counts ec
              on ec.content_id = ac.content_id
             and ec.rn = 1
            left join latest_cluster_runs lcr
              on lcr.content_id = ac.content_id
             and lcr.platform = ac.platform
            group by ac.content_id, ec.emotion, lcr.cluster_count
        )
        """,
        params,
    )


def _conversation_comments_cte(
    filters: AnalyticsFilters,
    *,
    require_comment_timestamp: bool = False,
) -> tuple[str, list[Any]]:
    filtered_cte, params = _filtered_cte(filters, name="filtered_content")
    comment_date_clause = ""
    if require_comment_timestamp:
        comment_date_clause = """
              and sc.commented_at is not null
              and sc.commented_at >= %s::date
              and sc.commented_at < (%s::date + interval '1 day')
        """
        params = [*params, filters.date_from, filters.date_to]
    return (
        filtered_cte
        + f"""
        , analyzed_comments as (
            select
                f.id as content_id,
                f.platform,
                f.author_username as source,
                left(nullif(btrim(coalesce(f.caption, '')), ''), 220) as text_preview,
                sc.id as comment_id,
                sc.commented_at::date as commented_day,
                sce.sentiment,
                sce.sentiment_status,
                sce.emotion,
                sce.emotion_status
            from filtered_content f
            join social_comments sc
              on sc.content_id = f.id
             and sc.platform = f.platform
            join social_comment_enrichments sce
              on sce.comment_id = sc.id
            where {VALID_COMMENT_CONDITION}
              and {ANALYZED_COMMENT_CONDITION}
              {comment_date_clause}
        )
        """,
        params,
    )


def _conversation_order_by(sort: str, *, highlights: bool = False) -> str:
    if sort == "most_negative":
        threshold_order = "" if highlights else f"case when valid_sentiment_comments >= {MIN_SENTIMENT_SAMPLE} then 0 else 1 end, "
        return (
            threshold_order
            + "negative_count::float / nullif(valid_sentiment_comments, 0) desc nulls last, "
            + "negative_count desc, analyzed_comments desc, published_at desc nulls last, content_id desc"
        )
    if sort == "most_positive":
        threshold_order = "" if highlights else f"case when valid_sentiment_comments >= {MIN_SENTIMENT_SAMPLE} then 0 else 1 end, "
        return (
            threshold_order
            + "positive_count::float / nullif(valid_sentiment_comments, 0) desc nulls last, "
            + "positive_count desc, analyzed_comments desc, published_at desc nulls last, content_id desc"
        )
    if sort == "most_polarized":
        threshold_order = "" if highlights else f"case when valid_sentiment_comments >= {MIN_POLARIZATION_SAMPLE} then 0 else 1 end, "
        return (
            threshold_order
            + "("
            + "((positive_count + negative_count)::float / nullif(valid_sentiment_comments, 0))"
            + " * (1 - (abs(positive_count - negative_count)::float / nullif(greatest(positive_count + negative_count, 1), 0)))"
            + " * (1 - (neutral_count::float / nullif(valid_sentiment_comments, 0)))"
            + ") desc nulls last, "
            + "analyzed_comments desc, published_at desc nulls last, content_id desc"
        )
    if sort == "recent":
        return "published_at desc nulls last, analyzed_comments desc, content_id desc"
    return "analyzed_comments desc, published_at desc nulls last, content_id desc"


def _conversation_item_from_row(row: tuple[Any, ...]) -> dict[str, Any]:
    positive = int(row[7] or 0)
    negative = int(row[8] or 0)
    neutral = int(row[9] or 0)
    denominator = positive + negative + neutral
    return {
        "content_id": int(row[0]),
        "source": row[1],
        "platform": row[2],
        "published_at": row[3],
        "text_preview": row[4],
        "content_url": row[5],
        "analyzed_comments": int(row[6] or 0),
        "sentiment": {
            "positive": positive,
            "negative": negative,
            "neutral": neutral,
        },
        "sentiment_percentages": {
            "positive": _percentage(positive, denominator),
            "negative": _percentage(negative, denominator),
            "neutral": _percentage(neutral, denominator),
        },
        "dominant_emotion": row[10],
        "cluster_count": int(row[11]) if row[11] is not None else None,
    }


def _rows_to_distribution(rows: list[tuple[Any, ...]]) -> list[dict[str, Any]]:
    total = sum(int(row[1] or 0) for row in rows)
    return [
        {
            "label": row[0],
            "count": int(row[1] or 0),
            "percentage": _percentage(int(row[1] or 0), total),
        }
        for row in rows
    ]


def _percentage(numerator: int, denominator: int) -> float:
    return round((numerator / denominator) * 100, 2) if denominator else 0.0
