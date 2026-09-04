from __future__ import annotations

from datetime import date, datetime
from math import ceil
from typing import Any

from app.db import db_connection
from app.features.analytics.schemas import AnalyticsFilters, GeoAnalyticsFilters
from app.features.content_management.comment_word_cloud import build_comment_word_cloud

TOP_LIMIT = 5

GEO_REGION_FIELDS = {
    "province": {
        "code": "province_code",
        "name": "province",
        "parent": "null::varchar",
    },
    "regency": {
        "code": "regency_code",
        "name": "regency",
        "parent": "province_code",
    },
    "district": {
        "code": "district_code",
        "name": "district",
        "parent": "regency_code",
    },
    "village": {
        "code": "village_code",
        "name": "village",
        "parent": "district_code",
    },
}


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


def get_engagement(filters: AnalyticsFilters, *, granularity: str = "day") -> dict[str, Any]:
    with db_connection() as connection:
        with connection.cursor() as cursor:
            items = _fetch_time_series(cursor, filters, granularity=granularity)
    return {"filters": filters, "items": items}


def get_top_topics(filters: AnalyticsFilters, *, limit: int = 8) -> dict[str, Any]:
    with db_connection() as connection:
        with connection.cursor() as cursor:
            items = _fetch_topic_metrics(cursor, filters, field="primary_topic", limit=limit)
    return {"filters": filters, "items": items, "available": True}


def get_topic_detail(filters: AnalyticsFilters, *, topic: str, subtopic_limit: int = 8) -> dict[str, Any]:
    topic_filters = filters.model_copy(update={"topic": topic})
    with db_connection() as connection:
        with connection.cursor() as cursor:
            totals = _fetch_topic_totals(cursor, topic_filters)
            subtopics = _fetch_topic_metrics(cursor, topic_filters, field="subtopic", limit=subtopic_limit)
    return {
        "filters": topic_filters,
        "topic": topic,
        "count": totals["count"],
        "previous_count": totals["previous_count"],
        "growth_rate": totals["growth_rate"],
        "subtopics": subtopics,
        "available": True,
    }


def _previous_period(filters: AnalyticsFilters) -> AnalyticsFilters:
    days = (filters.date_to - filters.date_from).days + 1
    previous_to = date.fromordinal(filters.date_from.toordinal() - 1)
    previous_from = date.fromordinal(previous_to.toordinal() - days + 1)
    return filters.model_copy(update={"date_from": previous_from, "date_to": previous_to})


def _filtered_cte(filters: AnalyticsFilters, name: str = "filtered") -> tuple[str, list[Any]]:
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
        with {name} as (
            select
                c.id,
                c.platform,
                c.author_username,
                c.caption,
                c.content_url,
                c.content_type,
                c.media_type,
                c.media_url,
                c.published_at::date as published_day,
                c.published_at,
                c.detail_status,
                coalesce(c.like_count, 0)::integer as likes,
                coalesce(c.comment_count, 0)::integer as comments,
                coalesce(c.share_count, 0)::integer as shares,
                coalesce(c.view_count, 0)::integer as views,
                coalesce(c.repost_count, 0)::integer as reposts,
                e.should_enrich,
                e.skip_reason,
                e.primary_topic,
                e.subtopic,
                e.main_entity,
                e.main_event,
                e.location,
                e.event_date,
                e.enrichment_status
            from social_contents c
            left join lateral (
                select
                    sce.should_enrich,
                    sce.skip_reason,
                    sce.primary_topic,
                    sce.subtopic,
                    sce.main_entity,
                    sce.main_event,
                    sce.location,
                    sce.event_date,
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


def _combine_ctes(first: str, second: str) -> str:
    return f"{first}, {second.strip().removeprefix('with ').strip()}"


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


def _fetch_time_series(cursor: Any, filters: AnalyticsFilters, *, granularity: str = "day") -> list[dict[str, Any]]:
    cte, params = _filtered_cte(filters)
    if granularity == "hour":
        cursor.execute(
            cte
            + """
            select
                buckets.bucket::timestamp,
                count(f.id)::integer,
                count(f.id) filter (where f.should_enrich is true)::integer,
                coalesce(sum(f.comments), 0)::integer,
                coalesce(sum(f.likes + f.comments + f.shares + f.views + f.reposts), 0)::integer,
                coalesce(sum(f.likes), 0)::integer,
                coalesce(sum(f.views), 0)::integer,
                coalesce(sum(f.shares), 0)::integer,
                coalesce(sum(f.reposts), 0)::integer
            from generate_series(
                %s::date::timestamp,
                (%s::date + interval '23 hours')::timestamp,
                interval '1 hour'
            ) buckets(bucket)
            left join filtered f on date_trunc('hour', f.published_at)::timestamp = buckets.bucket
            group by buckets.bucket
            order by buckets.bucket
            """,
            [*params, filters.date_from, filters.date_to],
        )
        return [_time_series_point_from_row(row) for row in cursor.fetchall()]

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
    return [_time_series_point_from_row(row) for row in cursor.fetchall()]


def _time_series_point_from_row(row: tuple[Any, ...]) -> dict[str, Any]:
    return {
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


def _fetch_breakdown(cursor: Any, filters: AnalyticsFilters, field: str, limit: int) -> list[dict[str, Any]]:
    items, _total = _fetch_breakdown_page(cursor, filters, field, limit, 0)
    return items


def _fetch_topic_metrics(cursor: Any, filters: AnalyticsFilters, *, field: str, limit: int) -> list[dict[str, Any]]:
    metric_fields = {
        "primary_topic": "primary_topic",
        "subtopic": "subtopic",
    }
    metric_field = metric_fields.get(field)
    if metric_field is None:
        raise ValueError("Unsupported topic metric field.")

    current_cte, current_params = _filtered_cte(filters, "current_filtered")
    previous_cte, previous_params = _filtered_cte(_previous_period(filters), "previous_filtered")
    cursor.execute(
        _combine_ctes(current_cte, previous_cte)
        + f"""
        , current_items as (
            select
                nullif(trim({metric_field}), '') as name,
                count(*)::integer as current_count
            from current_filtered
            where nullif(trim({metric_field}), '') is not null
            group by name
        ),
        previous_items as (
            select
                nullif(trim({metric_field}), '') as name,
                count(*)::integer as previous_count
            from previous_filtered
            where nullif(trim({metric_field}), '') is not null
            group by name
        )
        select
            current_items.name,
            current_items.current_count,
            coalesce(previous_items.previous_count, 0)::integer as previous_count,
            case
                when coalesce(previous_items.previous_count, 0) = 0 then null
                else round(
                    ((current_items.current_count - previous_items.previous_count) * 100.0 / previous_items.previous_count)::numeric,
                    1
                )
            end as growth_rate
        from current_items
        left join previous_items on previous_items.name = current_items.name
        order by current_items.current_count desc, current_items.name asc
        limit %s
        """,
        [*current_params, *previous_params, limit],
    )
    return [
        {
            "name": row[0],
            "count": int(row[1] or 0),
            "previous_count": int(row[2] or 0),
            "growth_rate": float(row[3]) if row[3] is not None else None,
        }
        for row in cursor.fetchall()
    ]


def _fetch_topic_totals(cursor: Any, filters: AnalyticsFilters) -> dict[str, Any]:
    current_cte, current_params = _filtered_cte(filters, "current_filtered")
    previous_cte, previous_params = _filtered_cte(_previous_period(filters), "previous_filtered")
    cursor.execute(
        _combine_ctes(current_cte, previous_cte)
        + """
        select
            (select count(*)::integer from current_filtered) as current_count,
            (select count(*)::integer from previous_filtered) as previous_count
        """,
        [*current_params, *previous_params],
    )
    row = cursor.fetchone() or (0, 0)
    current_count = int(row[0] or 0)
    previous_count = int(row[1] or 0)
    return {
        "count": current_count,
        "previous_count": previous_count,
        "growth_rate": _growth_rate(current_count, previous_count),
    }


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
                platform,
                coalesce(nullif(trim(author_username), ''), 'Tidak diketahui') as account,
                count(*)::integer as content,
                count(*) filter (where should_enrich is true)::integer as relevant,
                coalesce(sum(likes + comments + shares + views + reposts), 0)::integer as engagement
            from filtered
            group by platform, account
        )
        select
            platform,
            account,
            content,
            relevant,
            engagement,
            count(*) over ()::integer as total_groups
        from grouped
        order by content desc, engagement desc, account asc, platform asc
        limit %s
        offset %s
        """,
        [*params, limit, offset],
    )
    items = []
    rows = cursor.fetchall()
    total = int(rows[0][5] or 0) if rows else 0
    for row in rows:
        content = int(row[2] or 0)
        relevant = int(row[3] or 0)
        items.append(
            {
                "account": row[1],
                "platform": row[0],
                "content": content,
                "relevant": relevant,
                "relevance_rate": round((relevant / content * 100) if content else 0, 1),
                "engagement": int(row[4] or 0),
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


def _growth_rate(current_value: int, previous_value: int) -> float | None:
    if previous_value == 0:
        return None
    return round(((current_value - previous_value) / previous_value) * 100, 1)


def get_issue_growth_counts(
    *,
    issue_ids: list[int],
    platform: str,
    assignment_version: str,
    current_start: datetime,
    current_end: datetime,
    previous_start: datetime,
    previous_end: datetime,
    now: datetime,
) -> dict[int, dict[str, int]]:
    if not issue_ids:
        return {}

    with db_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                with issue_content as (
                    select
                        ass.issue_id,
                        coalesce(c.published_at::timestamptz, ass.assigned_at, ass.created_at) as observed_at
                    from social_content_issue_assignments ass
                    join social_contents c
                      on c.id = ass.social_content_id
                     and c.platform = %s
                    join social_issues si
                      on si.id = ass.issue_id
                     and si.status <> 'DELETED'
                    where ass.issue_id = any(%s::bigint[])
                      and ass.assignment_version = %s
                      and ass.assignment_status = 'ASSIGNED'
                      and ass.issue_id is not null
                )
                select
                    issue_id,
                    count(*) filter (
                        where observed_at >= %s::timestamptz
                          and observed_at < %s::timestamptz
                    )::integer as current_value,
                    count(*) filter (
                        where observed_at >= %s::timestamptz
                          and observed_at < %s::timestamptz
                    )::integer as previous_value,
                    count(*) filter (
                        where observed_at >= (%s::timestamptz - interval '1 hour')
                          and observed_at < %s::timestamptz
                    )::integer as velocity_1h,
                    count(*) filter (
                        where observed_at >= (%s::timestamptz - interval '6 hours')
                          and observed_at < %s::timestamptz
                    )::integer as velocity_6h,
                    count(*) filter (
                        where observed_at >= (%s::timestamptz - interval '24 hours')
                          and observed_at < %s::timestamptz
                    )::integer as velocity_24h
                from issue_content
                group by issue_id
                """,
                (
                    platform,
                    issue_ids,
                    assignment_version,
                    current_start,
                    current_end,
                    previous_start,
                    previous_end,
                    now,
                    now,
                    now,
                    now,
                    now,
                    now,
                ),
            )
            rows = cursor.fetchall()

    return {
        int(row[0]): {
            "current_value": int(row[1] or 0),
            "previous_value": int(row[2] or 0),
            "velocity_1h": int(row[3] or 0),
            "velocity_6h": int(row[4] or 0),
            "velocity_24h": int(row[5] or 0),
        }
        for row in rows
    }


def get_issue_comment_analytics(
    *,
    issue_id: int,
    platform: str,
    assignment_version: str,
    representative_limit: int,
) -> dict[str, Any]:
    cte = """
        with scoped_comments as (
            select
                sc.id,
                sc.content_id,
                sc.username,
                sc.comment_text,
                sc.like_count,
                sc.commented_at,
                sce.sentiment,
                sce.sentiment_status,
                sce.emotion,
                sce.emotion_status,
                sce.processed_at
            from social_content_issue_assignments ass
            join social_contents c
              on c.id = ass.social_content_id
             and c.platform = %s
            join social_comments sc
              on sc.content_id = c.id
             and sc.platform = c.platform
            left join social_comment_enrichments sce
              on sce.comment_id = sc.id
            where ass.issue_id = %s
              and ass.assignment_version = %s
              and ass.assignment_status = 'ASSIGNED'
              and sc.comment_text is not null
              and btrim(sc.comment_text) <> ''
        )
    """
    return _fetch_comment_analytics(
        cte=cte,
        params=(platform, issue_id, assignment_version),
        representative_limit=representative_limit,
    )


def get_issue_comment_word_cloud(
    *,
    issue_id: int,
    platform: str,
    assignment_version: str,
    limit: int,
) -> list[dict[str, int]]:
    with db_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                select sc.comment_text
                from social_content_issue_assignments ass
                join social_contents c
                  on c.id = ass.social_content_id
                 and c.platform = %s
                join social_comments sc
                  on sc.content_id = c.id
                 and sc.platform = c.platform
                join social_comment_enrichments sce
                  on sce.comment_id = sc.id
                where ass.issue_id = %s
                  and ass.assignment_version = %s
                  and ass.assignment_status = 'ASSIGNED'
                  and (sce.sentiment_status = 'DONE' or sce.emotion_status = 'DONE')
                  and sc.comment_text is not null
                  and btrim(sc.comment_text) <> ''
                """,
                (platform, issue_id, assignment_version),
            )
            rows = cursor.fetchall()

    return build_comment_word_cloud((row[0] for row in rows), limit=limit)


def get_issue_geographic_analytics(
    *,
    issue_id: int,
    platform: str,
    assignment_version: str,
) -> dict[str, Any]:
    with db_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                with issue_contents as (
                    select distinct ass.social_content_id
                    from social_content_issue_assignments ass
                    join social_contents c
                      on c.id = ass.social_content_id
                     and c.platform = %s
                    where ass.issue_id = %s
                      and ass.assignment_version = %s
                      and ass.assignment_status = 'ASSIGNED'
                ),
                latest_geo as (
                    select distinct on (g.social_content_id)
                        g.social_content_id,
                        coalesce(
                            nullif(btrim(g.canonical_name), ''),
                            nullif(btrim(g.regency), ''),
                            nullif(btrim(g.province), '')
                        ) as location_name,
                        round(g.latitude::numeric, 6)::double precision as latitude,
                        round(g.longitude::numeric, 6)::double precision as longitude
                    from social_content_geo_normalizations g
                    join issue_contents ic
                      on ic.social_content_id = g.social_content_id
                    where g.latitude is not null
                      and g.longitude is not null
                      and g.status in ('MATCHED', 'PARTIAL_MATCH')
                      and (
                        nullif(btrim(g.canonical_name), '') is not null
                        or nullif(btrim(g.regency), '') is not null
                        or nullif(btrim(g.province), '') is not null
                      )
                    order by g.social_content_id, g.processed_at desc nulls last, g.id desc
                ),
                location_rollup as (
                    select
                        location_name,
                        latitude,
                        longitude,
                        count(distinct social_content_id)::integer as content_count,
                        array_agg(distinct social_content_id order by social_content_id) as content_ids
                    from latest_geo
                    group by location_name, latitude, longitude
                ),
                analyzed_by_location as (
                    select
                        lg.location_name,
                        lg.latitude,
                        lg.longitude,
                        count(*) filter (
                            where sce.sentiment_status = 'DONE'
                               or sce.emotion_status = 'DONE'
                        )::integer as analyzed_comments,
                        count(*) filter (
                            where sce.sentiment_status = 'DONE'
                              and sce.sentiment = 'NEGATIVE'
                        )::integer as negative_comments,
                        count(*) filter (
                            where sce.sentiment_status = 'DONE'
                              and sce.sentiment is not null
                        )::integer as valid_sentiment_comments
                    from latest_geo lg
                    join social_comments sc
                      on sc.content_id = lg.social_content_id
                     and sc.platform = %s
                    left join social_comment_enrichments sce
                      on sce.comment_id = sc.id
                    where sc.comment_text is not null
                      and btrim(sc.comment_text) <> ''
                    group by lg.location_name, lg.latitude, lg.longitude
                ),
                sentiment_by_location as (
                    select
                        location_name,
                        latitude,
                        longitude,
                        sentiment
                    from (
                        select
                            lg.location_name,
                            lg.latitude,
                            lg.longitude,
                            sce.sentiment,
                            row_number() over (
                                partition by lg.location_name, lg.latitude, lg.longitude
                                order by count(*) desc, sce.sentiment asc
                            ) as rank
                        from latest_geo lg
                        join social_comments sc
                          on sc.content_id = lg.social_content_id
                         and sc.platform = %s
                        join social_comment_enrichments sce
                          on sce.comment_id = sc.id
                        where sce.sentiment_status = 'DONE'
                          and sce.sentiment is not null
                        group by lg.location_name, lg.latitude, lg.longitude, sce.sentiment
                    ) ranked
                    where rank = 1
                ),
                emotion_by_location as (
                    select
                        location_name,
                        latitude,
                        longitude,
                        emotion
                    from (
                        select
                            lg.location_name,
                            lg.latitude,
                            lg.longitude,
                            sce.emotion,
                            row_number() over (
                                partition by lg.location_name, lg.latitude, lg.longitude
                                order by count(*) desc, sce.emotion asc
                            ) as rank
                        from latest_geo lg
                        join social_comments sc
                          on sc.content_id = lg.social_content_id
                         and sc.platform = %s
                        join social_comment_enrichments sce
                          on sce.comment_id = sc.id
                        where sce.emotion_status = 'DONE'
                          and sce.emotion is not null
                        group by lg.location_name, lg.latitude, lg.longitude, sce.emotion
                    ) ranked
                    where rank = 1
                )
                select
                    (select count(*)::integer from issue_contents) as total_issue_contents,
                    (select count(distinct social_content_id)::integer from latest_geo) as geolocated_contents,
                    lr.location_name,
                    lr.latitude,
                    lr.longitude,
                    lr.content_count,
                    lr.content_ids,
                    coalesce(al.analyzed_comments, 0)::integer as analyzed_comments,
                    coalesce(al.negative_comments, 0)::integer as negative_comments,
                    coalesce(al.valid_sentiment_comments, 0)::integer as valid_sentiment_comments,
                    sl.sentiment as dominant_sentiment,
                    el.emotion as dominant_emotion
                from location_rollup lr
                left join analyzed_by_location al
                  on al.location_name = lr.location_name
                 and al.latitude = lr.latitude
                 and al.longitude = lr.longitude
                left join sentiment_by_location sl
                  on sl.location_name = lr.location_name
                 and sl.latitude = lr.latitude
                 and sl.longitude = lr.longitude
                left join emotion_by_location el
                  on el.location_name = lr.location_name
                 and el.latitude = lr.latitude
                 and el.longitude = lr.longitude
                order by lr.content_count desc, analyzed_comments desc, lr.location_name asc
                """,
                (platform, issue_id, assignment_version, platform, platform, platform),
            )
            rows = cursor.fetchall()

    total_issue_contents = int(rows[0][0] or 0) if rows else 0
    geolocated_contents = int(rows[0][1] or 0) if rows else 0
    locations = []
    for row in rows:
        content_count = int(row[5] or 0)
        analyzed_comments = int(row[7] or 0)
        negative_comments = int(row[8] or 0)
        valid_sentiment_comments = int(row[9] or 0)
        locations.append(
            {
                "name": row[2],
                "latitude": row[3],
                "longitude": row[4],
                "content_count": content_count,
                "content_ids": [int(content_id) for content_id in (row[6] or [])],
                "content_percentage": _percentage(content_count, total_issue_contents),
                "analyzed_comments": analyzed_comments,
                "negative_sentiment_percentage": _percentage(negative_comments, valid_sentiment_comments),
                "dominant_sentiment": row[10],
                "dominant_emotion": row[11],
            }
        )

    return {
        "total_issue_contents": total_issue_contents,
        "geolocated_contents": geolocated_contents,
        "locations": locations,
    }


def list_issue_analyzed_comments(
    *,
    issue_id: int,
    platform: str,
    assignment_version: str,
    page: int,
    page_size: int,
) -> dict[str, Any]:
    offset = (max(page, 1) - 1) * page_size
    params = (platform, issue_id, assignment_version)
    cte = """
        with issue_comments as (
            select
                sc.id,
                sc.content_id,
                sc.username,
                sc.comment_text,
                sc.like_count,
                sc.commented_at,
                sce.sentiment,
                sce.emotion,
                sce.processed_at
            from social_content_issue_assignments ass
            join social_contents c
              on c.id = ass.social_content_id
             and c.platform = %s
            join social_comments sc
              on sc.content_id = c.id
             and sc.platform = c.platform
            join social_comment_enrichments sce
              on sce.comment_id = sc.id
            where ass.issue_id = %s
              and ass.assignment_version = %s
              and ass.assignment_status = 'ASSIGNED'
              and (sce.sentiment_status = 'DONE' or sce.emotion_status = 'DONE')
              and sc.comment_text is not null
              and btrim(sc.comment_text) <> ''
        )
    """
    with db_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(cte + "select count(*)::integer from issue_comments", params)
            total_items = int((cursor.fetchone() or (0,))[0] or 0)
            cursor.execute(
                cte
                + """
                select
                    id,
                    content_id,
                    username,
                    comment_text,
                    like_count,
                    commented_at,
                    sentiment,
                    emotion
                from issue_comments
                order by
                    coalesce(like_count, 0) desc,
                    processed_at desc nulls last,
                    commented_at desc nulls last,
                    id desc
                limit %s offset %s
                """,
                (*params, page_size, offset),
            )
            rows = cursor.fetchall()

    return {
        "items": [
            {
                "comment_id": int(row[0]),
                "content_id": int(row[1]),
                "username": row[2],
                "text": row[3],
                "like_count": row[4],
                "commented_at": row[5],
                "sentiment": row[6],
                "emotion": row[7],
            }
            for row in rows
        ],
        "page": max(page, 1),
        "page_size": page_size,
        "total_items": total_items,
        "total_pages": ceil(total_items / page_size) if total_items else 0,
    }


def get_content_comment_analytics(
    *,
    content_id: int,
    platform: str,
    representative_limit: int,
) -> dict[str, Any]:
    cte = """
        with scoped_comments as (
            select
                sc.id,
                sc.content_id,
                sc.username,
                sc.comment_text,
                sc.like_count,
                sc.commented_at,
                sce.sentiment,
                sce.sentiment_status,
                sce.emotion,
                sce.emotion_status,
                sce.processed_at
            from social_comments sc
            left join social_comment_enrichments sce
              on sce.comment_id = sc.id
            where sc.content_id = %s
              and sc.platform = %s
              and sc.comment_text is not null
              and btrim(sc.comment_text) <> ''
        )
    """
    return _fetch_comment_analytics(
        cte=cte,
        params=(content_id, platform),
        representative_limit=representative_limit,
    )


def list_high_engagement_contents(
    *,
    platform: str,
    assignment_version: str,
    limit: int,
) -> list[dict[str, Any]]:
    with db_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                """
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
                    coalesce(e.enrichment_status, 'PENDING') as enrichment_status,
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
                    (
                        coalesce(c.like_count, 0)
                        + coalesce(c.comment_count, 0)
                        + coalesce(c.share_count, 0)
                        + coalesce(c.view_count, 0)
                        + coalesce(c.repost_count, 0)
                    )::integer as engagement_score
                from social_contents c
                left join lateral (
                    select
                        sce.should_enrich,
                        sce.skip_reason,
                        sce.primary_topic,
                        sce.subtopic,
                        sce.main_entity,
                        sce.main_event,
                        sce.location,
                        sce.event_date,
                        sce.enrichment_status,
                        sce.processed_at,
                        sce.updated_at,
                        sce.id
                    from social_content_enrichments sce
                    where sce.social_content_id = c.id
                    order by sce.processed_at desc nulls last, sce.updated_at desc, sce.id desc
                    limit 1
                ) e on true
                left join lateral (
                    select
                        a.issue_id,
                        a.assignment_status,
                        a.updated_at,
                        a.id
                    from social_content_issue_assignments a
                    where a.social_content_id = c.id
                      and a.assignment_version = %s
                    order by a.updated_at desc, a.id desc
                    limit 1
                ) ass on true
                left join social_issues si
                  on si.id = ass.issue_id
                 and si.status <> 'DELETED'
                where c.platform = %s
                  and c.detail_status = 'DONE'
                order by engagement_score desc, c.published_at desc nulls last, c.id desc
                limit %s
                """,
                (assignment_version, platform, limit),
            )
            rows = cursor.fetchall()

    return [_engagement_content_from_row(row) for row in rows]


def list_top_contents(
    *,
    filters: AnalyticsFilters,
    assignment_version: str,
    limit: int,
    sort: str,
) -> list[dict[str, Any]]:
    order_by = {
        "engagement": "engagement_score desc, f.published_at desc nulls last, f.id desc",
        "comments": "f.comments desc, engagement_score desc, f.published_at desc nulls last, f.id desc",
    }.get(sort)
    if order_by is None:
        raise ValueError("Unsupported top content sort.")

    cte, params = _filtered_cte(filters)
    with db_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                cte
                + f"""
                select
                    f.id,
                    f.platform,
                    f.author_username,
                    f.caption,
                    f.published_at,
                    f.should_enrich,
                    f.skip_reason,
                    f.primary_topic,
                    f.subtopic,
                    f.main_entity,
                    f.main_event,
                    f.location,
                    f.event_date,
                    coalesce(f.enrichment_status, 'PENDING') as enrichment_status,
                    ass.issue_id,
                    si.name as issue_name,
                    si.issue_scope,
                    si.status as issue_status,
                    ass.assignment_status,
                    f.content_url,
                    f.content_type,
                    f.media_type,
                    f.media_url,
                    f.likes,
                    f.comments,
                    f.shares,
                    f.views,
                    f.reposts,
                    (
                        f.likes
                        + f.comments
                        + f.shares
                        + f.views
                        + f.reposts
                    )::integer as engagement_score,
                    exists (
                        select 1
                        from social_comments sc
                        join social_comment_enrichments sce
                          on sce.comment_id = sc.id
                        where sc.content_id = f.id
                          and sc.platform = f.platform
                          and (sce.sentiment_status = 'DONE' or sce.emotion_status = 'DONE')
                        limit 1
                    ) as audience_reaction_available
                from filtered f
                left join lateral (
                    select
                        a.issue_id,
                        a.assignment_status,
                        a.updated_at,
                        a.id
                    from social_content_issue_assignments a
                    where a.social_content_id = f.id
                      and a.assignment_version = %s
                    order by a.updated_at desc, a.id desc
                    limit 1
                ) ass on true
                left join social_issues si
                  on si.id = ass.issue_id
                 and si.status <> 'DELETED'
                where f.detail_status = 'DONE'
                order by {order_by}
                limit %s
                """,
                [*params, assignment_version, limit],
            )
            rows = cursor.fetchall()

    return [_engagement_content_from_row(row) for row in rows]


def list_geo_region_growth_counts(
    *,
    filters: GeoAnalyticsFilters,
    level: str,
    current_start: datetime,
    current_end: datetime,
    previous_start: datetime,
    previous_end: datetime,
    region_codes: list[str] | None = None,
    limit: int | None = None,
) -> list[dict[str, Any]]:
    fields = _geo_region_fields(level)
    code_field = fields["code"]
    name_field = fields["name"]
    parent_field = fields["parent"]
    cte, params = _geo_analytics_cte(
        filters,
        start_date=previous_start.date(),
        end_date=current_end.date(),
    )
    clauses = [f"{code_field} is not null"]
    select_params: list[Any] = [current_start, current_end, previous_start, previous_end]
    where_params: list[Any] = []
    limit_params: list[Any] = []
    if region_codes:
        clauses.append(f"{code_field} = any(%s::text[])")
        where_params.append(region_codes)
    limit_sql = ""
    if limit is not None:
        limit_sql = "limit %s"
        limit_params.append(limit)

    with db_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                cte
                + f"""
                select
                    {code_field} as region_code,
                    coalesce(min(nullif(btrim({name_field}), '')), {code_field}) as region_name,
                    {parent_field} as parent_code,
                    count(*) filter (
                        where observed_at >= %s::timestamptz
                          and observed_at < %s::timestamptz
                    )::integer as current_value,
                    count(*) filter (
                        where observed_at >= %s::timestamptz
                          and observed_at < %s::timestamptz
                    )::integer as previous_value
                from filtered_geo
                where {" and ".join(clauses)}
                group by {code_field}, {parent_field}
                order by
                    (
                        count(*) filter (
                            where observed_at >= %s::timestamptz
                              and observed_at < %s::timestamptz
                        )
                        -
                        count(*) filter (
                            where observed_at >= %s::timestamptz
                              and observed_at < %s::timestamptz
                        )
                    ) desc,
                    current_value desc,
                    region_name asc
                {limit_sql}
                """,
                [
                    *params,
                    *select_params,
                    *where_params,
                    current_start,
                    current_end,
                    previous_start,
                    previous_end,
                    *limit_params,
                ],
            )
            rows = cursor.fetchall()

    return [
        {
            "region_code": str(row[0]),
            "region_name": str(row[1]) if row[1] is not None else str(row[0]),
            "parent_code": str(row[2]) if row[2] is not None else None,
            "current_value": int(row[3] or 0),
            "previous_value": int(row[4] or 0),
        }
        for row in rows
    ]


def get_geo_activity_trend(
    *,
    filters: GeoAnalyticsFilters,
    level: str,
    region_code: str,
    date_from: date,
    date_to: date,
) -> list[dict[str, Any]]:
    fields = _geo_region_fields(level)
    code_field = fields["code"]
    cte, params = _geo_analytics_cte(filters, start_date=date_from, end_date=date_to)

    with db_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                cte
                + f"""
                select
                    days.day::date,
                    count(fg.social_content_id)::integer
                from generate_series(%s::date, %s::date, interval '1 day') days(day)
                left join filtered_geo fg
                  on fg.observed_day = days.day::date
                 and fg.{code_field} = %s
                group by days.day
                order by days.day
                """,
                [*params, date_from, date_to, region_code],
            )
            rows = cursor.fetchall()

    return [{"date": row[0], "contents": int(row[1] or 0)} for row in rows]


def get_geo_top_issue_by_region(
    *,
    filters: GeoAnalyticsFilters,
    level: str,
    region_codes: list[str],
    assignment_version: str,
) -> dict[str, dict[str, Any]]:
    if not region_codes:
        return {}

    fields = _geo_region_fields(level)
    code_field = fields["code"]
    cte, params = _geo_analytics_cte(filters, require_geo_reference=True)
    with db_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                cte
                + f"""
                , ranked as (
                    select
                        fg.{code_field} as region_code,
                        si.id,
                        si.name,
                        si.issue_scope,
                        si.primary_topic,
                        si.subtopic,
                        si.status,
                        count(distinct fg.social_content_id)::integer as content_count,
                        min(fg.observed_at) as first_seen_at,
                        max(fg.observed_at) as last_seen_at,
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
                        row_number() over (
                            partition by fg.{code_field}
                            order by count(distinct fg.social_content_id) desc,
                                     max(fg.observed_at) desc nulls last,
                                     si.id desc
                        ) as row_number
                    from filtered_geo fg
                    join social_content_issue_assignments ass
                      on ass.social_content_id = fg.social_content_id
                     and ass.assignment_version = %s
                     and ass.assignment_status = 'ASSIGNED'
                     and ass.issue_id is not null
                    join social_issues si
                      on si.id = ass.issue_id
                     and si.status <> 'DELETED'
                    where fg.{code_field} = any(%s::text[])
                    group by
                        fg.{code_field},
                        si.id,
                        si.name,
                        si.issue_scope,
                        si.primary_topic,
                        si.subtopic,
                        si.status,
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
                        si.merged_into_issue_id
                )
                select *
                from ranked
                where row_number = 1
                """,
                [*params, assignment_version, region_codes],
            )
            rows = cursor.fetchall()

    return {str(row[0]): _issue_from_geo_row(row) for row in rows}


def list_geo_region_issues(
    *,
    filters: GeoAnalyticsFilters,
    level: str,
    region_code: str,
    assignment_version: str,
    page: int,
    page_size: int,
) -> dict[str, Any]:
    fields = _geo_region_fields(level)
    code_field = fields["code"]
    offset = (page - 1) * page_size
    cte, params = _geo_analytics_cte(filters, require_geo_reference=True)

    with db_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                cte
                + f"""
                select count(*)::integer
                from (
                    select si.id
                    from filtered_geo fg
                    join social_content_issue_assignments ass
                      on ass.social_content_id = fg.social_content_id
                     and ass.assignment_version = %s
                     and ass.assignment_status = 'ASSIGNED'
                     and ass.issue_id is not null
                    join social_issues si
                      on si.id = ass.issue_id
                     and si.status <> 'DELETED'
                    where fg.{code_field} = %s
                    group by si.id
                ) region_issues
                """,
                [*params, assignment_version, region_code],
            )
            total_items = int((cursor.fetchone() or (0,))[0] or 0)

            cursor.execute(
                cte
                + f"""
                select
                    fg.{code_field} as region_code,
                    si.id,
                    si.name,
                    si.issue_scope,
                    si.primary_topic,
                    si.subtopic,
                    si.status,
                    count(distinct fg.social_content_id)::integer as content_count,
                    min(fg.observed_at) as first_seen_at,
                    max(fg.observed_at) as last_seen_at,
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
                    si.merged_into_issue_id
                from filtered_geo fg
                join social_content_issue_assignments ass
                  on ass.social_content_id = fg.social_content_id
                 and ass.assignment_version = %s
                 and ass.assignment_status = 'ASSIGNED'
                 and ass.issue_id is not null
                join social_issues si
                  on si.id = ass.issue_id
                 and si.status <> 'DELETED'
                where fg.{code_field} = %s
                group by
                    fg.{code_field},
                    si.id,
                    si.name,
                    si.issue_scope,
                    si.primary_topic,
                    si.subtopic,
                    si.status,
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
                    si.merged_into_issue_id
                order by content_count desc, last_seen_at desc nulls last, si.id desc
                limit %s offset %s
                """,
                [*params, assignment_version, region_code, page_size, offset],
            )
            rows = cursor.fetchall()

    return {
        "items": [_issue_from_geo_row(row) for row in rows],
        "total_items": total_items,
        "page": page,
        "page_size": page_size,
        "total_pages": ceil(total_items / page_size) if total_items else 0,
    }


def _fetch_comment_analytics(
    *,
    cte: str,
    params: tuple[Any, ...],
    representative_limit: int,
) -> dict[str, Any]:
    with db_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                cte
                + """
                select
                    count(*)::integer as total_comments,
                    count(*) filter (
                        where sentiment_status = 'DONE'
                           or emotion_status = 'DONE'
                    )::integer as analyzed_comment_count,
                    count(distinct content_id) filter (
                        where sentiment_status = 'DONE'
                           or emotion_status = 'DONE'
                    )::integer as analyzed_content_count,
                    count(*) filter (
                        where sentiment_status = 'DONE'
                          and sentiment = 'NEGATIVE'
                    )::integer as negative_comment_count,
                    count(*) filter (
                        where sentiment_status = 'DONE'
                          and sentiment is not null
                    )::integer as valid_sentiment_comment_count
                from scoped_comments
                """,
                params,
            )
            summary_row = cursor.fetchone() or (0, 0, 0, 0, 0)

            cursor.execute(
                cte
                + """
                select sentiment, count(*)::integer
                from scoped_comments
                where sentiment_status = 'DONE'
                  and sentiment is not null
                group by sentiment
                order by count(*) desc, sentiment asc
                """,
                params,
            )
            sentiment_distribution = {str(row[0]): int(row[1] or 0) for row in cursor.fetchall()}

            cursor.execute(
                cte
                + """
                select emotion, count(*)::integer
                from scoped_comments
                where emotion_status = 'DONE'
                  and emotion is not null
                group by emotion
                order by count(*) desc, emotion asc
                """,
                params,
            )
            emotion_distribution = {str(row[0]): int(row[1] or 0) for row in cursor.fetchall()}

            cursor.execute(
                cte
                + """
                select
                    date(commented_at) as commented_day,
                    count(*) filter (where sentiment = 'POSITIVE')::integer as positive,
                    count(*) filter (where sentiment = 'NEGATIVE')::integer as negative,
                    count(*) filter (where sentiment = 'NEUTRAL')::integer as neutral
                from scoped_comments
                where sentiment_status = 'DONE'
                  and sentiment is not null
                  and commented_at is not null
                group by commented_day
                order by commented_day
                """,
                params,
            )
            sentiment_trend = []
            for row in cursor.fetchall():
                positive = int(row[1] or 0)
                negative = int(row[2] or 0)
                neutral = int(row[3] or 0)
                total = positive + negative + neutral
                sentiment_trend.append(
                    {
                        "date": row[0],
                        "positive": positive,
                        "negative": negative,
                        "neutral": neutral,
                        "positive_percentage": _percentage(positive, total),
                        "negative_percentage": _percentage(negative, total),
                        "neutral_percentage": _percentage(neutral, total),
                    }
                )

            cursor.execute(
                cte
                + """
                select
                    id,
                    content_id,
                    username,
                    comment_text,
                    like_count,
                    commented_at,
                    sentiment,
                    emotion
                from scoped_comments
                where sentiment_status = 'DONE'
                   or emotion_status = 'DONE'
                order by
                    coalesce(like_count, 0) desc,
                    processed_at desc nulls last,
                    commented_at desc nulls last,
                    id desc
                limit %s
                """,
                (*params, representative_limit),
            )
            representatives = [
                {
                    "comment_id": int(row[0]),
                    "content_id": int(row[1]),
                    "username": row[2],
                    "text": row[3],
                    "like_count": row[4],
                    "commented_at": row[5],
                    "sentiment": row[6],
                    "emotion": row[7],
                }
                for row in cursor.fetchall()
            ]

    return {
        "total_comments": int(summary_row[0] or 0),
        "analyzed_comment_count": int(summary_row[1] or 0),
        "analyzed_content_count": int(summary_row[2] or 0),
        "negative_sentiment_percentage": _percentage(int(summary_row[3] or 0), int(summary_row[4] or 0)),
        "dominant_emotion": next(iter(emotion_distribution), None),
        "sentiment_distribution": sentiment_distribution,
        "emotion_distribution": emotion_distribution,
        "sentiment_trend": sentiment_trend,
        "representative_comments": representatives,
    }


def _engagement_content_from_row(row: tuple[Any, ...]) -> dict[str, Any]:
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
        "content_url": row[19] or "",
        "content_type": row[20],
        "media_type": row[21],
        "media_url": row[22],
        "like_count": row[23],
        "comment_count": row[24],
        "share_count": row[25],
        "view_count": row[26],
        "repost_count": row[27],
        "engagement_score": int(row[28] or 0),
        "audience_reaction_available": bool(row[29]) if len(row) > 29 else False,
    }


def _geo_analytics_cte(
    filters: GeoAnalyticsFilters,
    *,
    start_date: date | None = None,
    end_date: date | None = None,
    require_geo_reference: bool = False,
) -> tuple[str, list[Any]]:
    clauses = [
        "g.status in ('MATCHED', 'PARTIAL_MATCH', 'AMBIGUOUS')",
        "coalesce(g.country, 'Indonesia') = 'Indonesia'",
        """
        (
            g.province_code is not null
            or g.regency_code is not null
            or g.district_code is not null
            or g.village_code is not null
        )
        """,
    ]
    params: list[Any] = []
    effective_start = start_date if start_date is not None else filters.start_date
    effective_end = end_date if end_date is not None else filters.end_date
    if effective_start is not None:
        clauses.append("coalesce(c.published_at::timestamptz, g.processed_at) >= %s::date")
        params.append(effective_start)
    if effective_end is not None:
        clauses.append("coalesce(c.published_at::timestamptz, g.processed_at) < (%s::date + interval '1 day')")
        params.append(effective_end)
    if filters.platform:
        clauses.append("c.platform = %s")
        params.append(filters.platform)
    if filters.primary_topic:
        clauses.append("e.primary_topic = %s")
        params.append(filters.primary_topic)
    if filters.subtopic:
        clauses.append("e.subtopic = %s")
        params.append(filters.subtopic)
    if filters.issue_id is not None:
        clauses.append(
            """
            exists (
                select 1
                from social_content_issue_assignments filter_ass
                where filter_ass.social_content_id = g.social_content_id
                  and filter_ass.assignment_status = 'ASSIGNED'
                  and filter_ass.issue_id = %s
            )
            """
        )
        params.append(filters.issue_id)
    if require_geo_reference:
        clauses.append("g.geo_reference_id is not null")

    return (
        f"""
        with filtered_geo as (
            select
                g.social_content_id,
                g.geo_reference_id,
                g.status,
                g.canonical_name,
                g.country,
                g.province_code,
                g.province,
                g.regency_code,
                g.regency,
                g.district_code,
                g.district,
                g.village_code,
                g.village,
                coalesce(c.published_at::timestamptz, g.processed_at) as observed_at,
                coalesce(c.published_at::timestamptz, g.processed_at)::date as observed_day,
                c.platform,
                e.primary_topic,
                e.subtopic
            from social_content_geo_normalizations g
            join social_contents c
              on c.id = g.social_content_id
            join social_content_enrichments e
              on e.id = g.content_enrichment_id
            where {" and ".join(clauses)}
        )
        """,
        params,
    )


def _geo_region_fields(level: str) -> dict[str, str]:
    if level not in GEO_REGION_FIELDS:
        raise ValueError("Unsupported geo region level.")
    return GEO_REGION_FIELDS[level]


def _percentage(numerator: int, denominator: int) -> float:
    if denominator <= 0:
        return 0.0
    return round((numerator / denominator) * 100, 2)


def _issue_from_geo_row(row: tuple[Any, ...]) -> dict[str, Any]:
    return {
        "id": int(row[1]),
        "issue_name": row[2],
        "issue_scope": row[3],
        "primary_topic": row[4],
        "subtopic": row[5],
        "status": row[6],
        "content_count": int(row[7] or 0),
        "first_seen_at": row[8],
        "last_seen_at": row[9],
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
        "member_count": int(row[20] or row[7] or 0),
        "merged_into_issue_id": row[21],
    }
