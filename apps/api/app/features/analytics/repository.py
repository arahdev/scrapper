from __future__ import annotations

from datetime import date
from typing import Any

from app.db import db_connection
from app.features.analytics.schemas import AnalyticsFilters

TOP_LIMIT = 5


def _clean_filter(value: str | None) -> str | None:
    cleaned = (value or "").strip()
    if not cleaned or cleaned.lower() in {"all", "semua", "semua platform", "semua topik", "semua entity", "semua lokasi"}:
        return None
    return cleaned


def build_filters(
    *,
    date_from: date,
    date_to: date,
    platform: str | None = None,
    topic: str | None = None,
    entity: str | None = None,
    location: str | None = None,
    search: str | None = None,
) -> AnalyticsFilters:
    return AnalyticsFilters(
        date_from=date_from,
        date_to=date_to,
        platform=_clean_filter(platform),
        topic=_clean_filter(topic),
        entity=_clean_filter(entity),
        location=_clean_filter(location),
        search=_clean_filter(search),
    )


def get_overview(filters: AnalyticsFilters) -> dict[str, Any]:
    with db_connection() as connection:
        with connection.cursor() as cursor:
            current = _fetch_summary(cursor, filters)
            previous = _fetch_summary(cursor, _previous_period(filters))
            content_volume = _fetch_time_series(cursor, filters)
            topic_distribution = _fetch_breakdown(cursor, filters, "primary_topic", TOP_LIMIT)
            top_topics = [item["label"] for item in topic_distribution]
            topic_trend = _fetch_topic_trend(cursor, filters, top_topics)
            top_entities = _fetch_breakdown(cursor, filters, "main_entity", TOP_LIMIT)
            top_locations = _fetch_breakdown(cursor, filters, "location", TOP_LIMIT)
            top_sources = _fetch_sources(cursor, filters, TOP_LIMIT)
            coverage = _fetch_coverage(cursor, filters)
            options = _fetch_options(cursor, filters)

    return {
        "filters": filters,
        "options": options,
        "kpis": _build_kpis(current, previous),
        "content_volume": content_volume,
        "topic_distribution": topic_distribution,
        "topic_trend": topic_trend,
        "top_entities": top_entities,
        "top_locations": top_locations,
        "top_sources": top_sources,
        "enrichment_coverage": coverage,
        "engagement_over_time": content_volume,
    }


def get_public_landing_summary(filters: AnalyticsFilters) -> dict[str, Any]:
    with db_connection() as connection:
        with connection.cursor() as cursor:
            current = _fetch_summary(cursor, filters)
            previous = _fetch_summary(cursor, _previous_period(filters))
            content_volume = _fetch_time_series(cursor, filters)
            topic_distribution = _fetch_breakdown(cursor, filters, "primary_topic", TOP_LIMIT)
            top_entities = _fetch_breakdown(cursor, filters, "main_entity", TOP_LIMIT)
            coverage = _fetch_coverage(cursor, filters)
            public_counts = _fetch_public_counts(cursor, filters)

    return {
        "filters": filters,
        "kpis": _build_kpis(current, previous),
        "content_volume": content_volume,
        "topic_distribution": topic_distribution,
        "top_entities": top_entities,
        "enrichment_coverage": coverage,
        **public_counts,
    }


def get_breakdown(filters: AnalyticsFilters, dimension: str, *, limit: int = 20, offset: int = 0) -> dict[str, Any]:
    field_by_dimension = {
        "topics": "primary_topic",
        "entities": "main_entity",
        "locations": "location",
    }
    with db_connection() as connection:
        with connection.cursor() as cursor:
            items, total = _fetch_breakdown_page(cursor, filters, field_by_dimension[dimension], limit, offset)
    return {"filters": filters, "items": items, "total": total}


def get_sources(filters: AnalyticsFilters, *, limit: int = 20, offset: int = 0) -> dict[str, Any]:
    with db_connection() as connection:
        with connection.cursor() as cursor:
            items, total = _fetch_sources_page(cursor, filters, limit, offset)
    return {"filters": filters, "items": items, "total": total}


def get_engagement(filters: AnalyticsFilters) -> dict[str, Any]:
    with db_connection() as connection:
        with connection.cursor() as cursor:
            items = _fetch_time_series(cursor, filters)
    return {"filters": filters, "items": items}


def _previous_period(filters: AnalyticsFilters) -> AnalyticsFilters:
    days = (filters.date_to - filters.date_from).days + 1
    previous_to = date.fromordinal(filters.date_from.toordinal() - 1)
    previous_from = date.fromordinal(previous_to.toordinal() - days + 1)
    return filters.model_copy(update={"date_from": previous_from, "date_to": previous_to})


def _filtered_cte(filters: AnalyticsFilters) -> tuple[str, list[Any]]:
    clauses = [
        "c.published_at is not null",
        "c.published_at >= %s::date",
        "c.published_at < (%s::date + interval '1 day')",
    ]
    params: list[Any] = [filters.date_from, filters.date_to]

    if filters.platform:
        clauses.append("c.platform = %s")
        params.append(filters.platform)
    if filters.topic:
        clauses.append("e.primary_topic = %s")
        params.append(filters.topic)
    if filters.entity:
        clauses.append("e.main_entity = %s")
        params.append(filters.entity)
    if filters.location:
        clauses.append("e.location = %s")
        params.append(filters.location)
    if filters.search:
        keyword = f"%{filters.search}%"
        clauses.append(
            """
            (
                c.caption ilike %s
                or c.caption_clean ilike %s
                or c.author_username ilike %s
                or e.primary_topic ilike %s
                or e.main_entity ilike %s
                or e.location ilike %s
            )
            """
        )
        params.extend([keyword, keyword, keyword, keyword, keyword, keyword])

    return (
        f"""
        with filtered as (
            select
                c.id,
                c.platform,
                c.author_username,
                c.published_at::date as published_day,
                coalesce(c.like_count, 0)::integer as likes,
                coalesce(c.comment_count, 0)::integer as comments,
                coalesce(c.share_count, 0)::integer as shares,
                coalesce(c.view_count, 0)::integer as views,
                coalesce(c.repost_count, 0)::integer as reposts,
                e.should_enrich,
                e.primary_topic,
                e.main_entity,
                e.location,
                e.enrichment_status
            from social_contents c
            left join lateral (
                select
                    sce.should_enrich,
                    sce.primary_topic,
                    sce.main_entity,
                    sce.location,
                    sce.enrichment_status,
                    sce.updated_at,
                    sce.id
                from social_content_enrichments sce
                where sce.social_content_id = c.id
                order by sce.updated_at desc, sce.id desc
                limit 1
            ) e on true
            where {" and ".join(clauses)}
        )
        """,
        params,
    )


def _fetch_summary(cursor: Any, filters: AnalyticsFilters) -> dict[str, Any]:
    cte, params = _filtered_cte(filters)
    cursor.execute(
        cte
        + """
        select
            count(*)::integer as total_content,
            count(*) filter (where should_enrich is true)::integer as relevant_content,
            coalesce(sum(comments), 0)::integer as total_comments,
            coalesce(sum(likes + comments + shares + views + reposts), 0)::integer as total_engagement
        from filtered
        """,
        params,
    )
    row = cursor.fetchone() or (0, 0, 0, 0)
    total_content = int(row[0] or 0)
    relevant_content = int(row[1] or 0)
    return {
        "total_content": total_content,
        "relevant_content": relevant_content,
        "relevance_rate": round((relevant_content / total_content * 100) if total_content else 0, 1),
        "total_comments": int(row[2] or 0),
        "total_engagement": int(row[3] or 0),
    }


def _fetch_time_series(cursor: Any, filters: AnalyticsFilters) -> list[dict[str, Any]]:
    cte, params = _filtered_cte(filters)
    cursor.execute(
        cte
        + """
        select
            days.day::date,
            count(f.id)::integer,
            count(f.id) filter (where f.should_enrich is true)::integer,
            coalesce(sum(f.comments), 0)::integer,
            coalesce(sum(f.likes + f.comments + f.shares + f.views + f.reposts), 0)::integer,
            coalesce(sum(f.likes), 0)::integer,
            coalesce(sum(f.views), 0)::integer,
            coalesce(sum(f.shares), 0)::integer,
            coalesce(sum(f.reposts), 0)::integer
        from generate_series(%s::date, %s::date, interval '1 day') days(day)
        left join filtered f on f.published_day = days.day::date
        group by days.day
        order by days.day
        """,
        [*params, filters.date_from, filters.date_to],
    )
    return [
        {
            "date": row[0],
            "contents": int(row[1] or 0),
            "relevant": int(row[2] or 0),
            "comments": int(row[3] or 0),
            "engagement": int(row[4] or 0),
            "likes": int(row[5] or 0),
            "views": int(row[6] or 0),
            "shares": int(row[7] or 0),
            "reposts": int(row[8] or 0),
        }
        for row in cursor.fetchall()
    ]


def _fetch_breakdown(cursor: Any, filters: AnalyticsFilters, field: str, limit: int) -> list[dict[str, Any]]:
    items, _total = _fetch_breakdown_page(cursor, filters, field, limit, 0)
    return items


def _fetch_breakdown_page(
    cursor: Any,
    filters: AnalyticsFilters,
    field: str,
    limit: int,
    offset: int,
) -> tuple[list[dict[str, Any]], int]:
    if field not in {"primary_topic", "main_entity", "location"}:
        raise ValueError("Unsupported analytics breakdown field.")
    cte, params = _filtered_cte(filters)
    cursor.execute(
        cte
        + f"""
        , grouped as (
            select
                coalesce(nullif(trim({field}), ''), 'Tidak diketahui') as label,
                count(*)::integer as value,
                count(*) filter (where should_enrich is true)::integer as relevant,
                coalesce(sum(comments), 0)::integer as comments,
                coalesce(sum(likes + comments + shares + views + reposts), 0)::integer as engagement
            from filtered
            group by label
        ),
        totals as (
            select
                coalesce(sum(value), 0)::integer as total_value,
                count(*)::integer as total_groups
            from grouped
        )
        select
            grouped.label,
            grouped.value,
            round((grouped.value * 100.0 / nullif(totals.total_value, 0))::numeric, 1) as percent,
            grouped.relevant,
            round((grouped.relevant * 100.0 / nullif(grouped.value, 0))::numeric, 1) as relevance_rate,
            grouped.comments,
            grouped.engagement,
            totals.total_groups
        from grouped
        cross join totals
        order by value desc, label asc
        limit %s
        offset %s
        """,
        [*params, limit, offset],
    )
    rows = cursor.fetchall()
    total = int(rows[0][7] or 0) if rows else 0
    return (
        [
            {
                "label": row[0],
                "value": int(row[1] or 0),
                "percent": float(row[2] or 0),
                "relevant": int(row[3] or 0),
                "relevance_rate": float(row[4] or 0),
                "comments": int(row[5] or 0),
                "engagement": int(row[6] or 0),
            }
            for row in rows
        ],
        total,
    )


def _fetch_topic_trend(cursor: Any, filters: AnalyticsFilters, topics: list[str]) -> list[dict[str, Any]]:
    if not topics:
        return []
    cte, params = _filtered_cte(filters)
    cursor.execute(
        cte
        + """
        select
            topic,
            days.day::date,
            count(f.id)::integer
        from unnest(%s::text[]) topics(topic)
        cross join generate_series(%s::date, %s::date, interval '1 day') days(day)
        left join filtered f
          on coalesce(nullif(trim(f.primary_topic), ''), 'Tidak diketahui') = topics.topic
         and f.published_day = days.day::date
        group by topic, days.day
        order by topic asc, days.day asc
        """,
        [*params, topics, filters.date_from, filters.date_to],
    )
    grouped: dict[str, list[dict[str, Any]]] = {topic: [] for topic in topics}
    for row in cursor.fetchall():
        grouped.setdefault(row[0], []).append(
            {
                "date": row[1],
                "contents": int(row[2] or 0),
                "relevant": 0,
                "comments": 0,
                "engagement": 0,
                "likes": 0,
                "views": 0,
                "shares": 0,
                "reposts": 0,
            }
        )
    return [{"topic": topic, "points": grouped.get(topic, [])} for topic in topics]


def _fetch_sources(cursor: Any, filters: AnalyticsFilters, limit: int) -> list[dict[str, Any]]:
    items, _total = _fetch_sources_page(cursor, filters, limit, 0)
    return items


def _fetch_sources_page(
    cursor: Any,
    filters: AnalyticsFilters,
    limit: int,
    offset: int,
) -> tuple[list[dict[str, Any]], int]:
    cte, params = _filtered_cte(filters)
    cursor.execute(
        cte
        + """
        , grouped as (
            select
                coalesce(nullif(trim(author_username), ''), 'Tidak diketahui') as account,
                count(*)::integer as content,
                count(*) filter (where should_enrich is true)::integer as relevant,
                coalesce(sum(likes + comments + shares + views + reposts), 0)::integer as engagement
            from filtered
            group by account
        )
        select
            account,
            content,
            relevant,
            engagement,
            count(*) over ()::integer as total_groups
        from grouped
        order by content desc, engagement desc, account asc
        limit %s
        offset %s
        """,
        [*params, limit, offset],
    )
    items = []
    rows = cursor.fetchall()
    total = int(rows[0][4] or 0) if rows else 0
    for row in rows:
        content = int(row[1] or 0)
        relevant = int(row[2] or 0)
        items.append(
            {
                "account": row[0],
                "content": content,
                "relevant": relevant,
                "relevance_rate": round((relevant / content * 100) if content else 0, 1),
                "engagement": int(row[3] or 0),
            }
        )
    return items, total


def _fetch_coverage(cursor: Any, filters: AnalyticsFilters) -> dict[str, Any]:
    cte, params = _filtered_cte(filters)
    cursor.execute(
        cte
        + """
        select
            count(*) filter (where should_enrich is true)::integer as relevant,
            count(*) filter (where should_enrich is false)::integer as skipped,
            count(*) filter (where should_enrich is null)::integer as pending,
            count(*)::integer as total
        from filtered
        """,
        params,
    )
    row = cursor.fetchone() or (0, 0, 0, 0)
    relevant = int(row[0] or 0)
    skipped = int(row[1] or 0)
    pending = int(row[2] or 0)
    total = int(row[3] or 0)
    return {
        "relevant": relevant,
        "skipped": skipped,
        "pending": pending,
        "total": total,
        "coverage_rate": round(((relevant + skipped) / total * 100) if total else 0, 1),
    }


def _fetch_public_counts(cursor: Any, filters: AnalyticsFilters) -> dict[str, int]:
    cte, params = _filtered_cte(filters)
    cursor.execute(
        cte
        + """
        select
            count(distinct nullif(trim(author_username), ''))::integer as source_count,
            count(distinct nullif(trim(primary_topic), ''))::integer as topic_count
        from filtered
        """,
        params,
    )
    row = cursor.fetchone() or (0, 0)
    return {
        "source_count": int(row[0] or 0),
        "topic_count": int(row[1] or 0),
    }


def _fetch_options(cursor: Any, filters: AnalyticsFilters) -> dict[str, list[str]]:
    option_filters = filters.model_copy(
        update={"platform": None, "topic": None, "entity": None, "location": None, "search": None}
    )
    cte, params = _filtered_cte(option_filters)
    cursor.execute(
        cte
        + """
        select
            array_remove(array_agg(distinct platform order by platform), null),
            array_remove(array_agg(distinct primary_topic order by primary_topic), null),
            array_remove(array_agg(distinct main_entity order by main_entity), null),
            array_remove(array_agg(distinct location order by location), null)
        from filtered
        """,
        params,
    )
    row = cursor.fetchone() or ([], [], [], [])
    return {
        "platforms": list(row[0] or []),
        "topics": list(row[1] or []),
        "entities": list(row[2] or []),
        "locations": list(row[3] or []),
    }


def _build_kpis(current: dict[str, Any], previous: dict[str, Any]) -> list[dict[str, Any]]:
    return [
        _kpi("total_content", "Total Content", current, previous),
        _kpi("relevant_content", "Relevant Content", current, previous),
        _kpi("relevance_rate", "Relevance Rate", current, previous, points=True),
        _kpi("total_comments", "Total Comments", current, previous),
        _kpi("total_engagement", "Total Engagement", current, previous),
    ]


def _kpi(key: str, label: str, current: dict[str, Any], previous: dict[str, Any], *, points: bool = False) -> dict[str, Any]:
    current_value = current.get(key, 0)
    previous_value = previous.get(key, 0)
    item: dict[str, Any] = {
        "key": key,
        "label": label,
        "value": current_value,
        "previous_value": previous_value,
    }
    if points:
        item["delta_points"] = round(float(current_value or 0) - float(previous_value or 0), 1)
    else:
        item["delta_percent"] = round(
            ((float(current_value or 0) - float(previous_value or 0)) / float(previous_value) * 100)
            if previous_value
            else 0,
            1,
        )
    return item
