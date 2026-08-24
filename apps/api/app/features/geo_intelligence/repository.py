from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Any

from app.db import db_connection


@dataclass(frozen=True)
class GeoIntelligenceFilterParams:
    start_date: date | None = None
    end_date: date | None = None
    platform: str | None = None
    primary_topic: str | None = None
    subtopic: str | None = None
    issue_id: int | None = None


REGION_FIELDS = {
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
}


def build_filters(
    *,
    start_date: date | None = None,
    end_date: date | None = None,
    platform: str | None = None,
    primary_topic: str | None = None,
    subtopic: str | None = None,
    issue_id: int | None = None,
) -> GeoIntelligenceFilterParams:
    return GeoIntelligenceFilterParams(
        start_date=start_date,
        end_date=end_date,
        platform=_clean_string(platform),
        primary_topic=_clean_string(primary_topic),
        subtopic=_clean_string(subtopic),
        issue_id=issue_id,
    )


def get_summary(filters: GeoIntelligenceFilterParams) -> dict[str, Any]:
    with db_connection() as connection:
        with connection.cursor() as cursor:
            cte, params = _filtered_geo_cte(filters)
            cursor.execute(
                cte
                + """
                select
                    count(*)::integer,
                    count(*) filter (where status = 'MATCHED')::integer,
                    count(*) filter (where status = 'PARTIAL_MATCH')::integer
                from filtered_geo
                """,
                params,
            )
            row = cursor.fetchone() or (0, 0, 0)

            top_province = _fetch_regions(cursor, filters, "province", limit=1)
            top_regency = _fetch_regions(cursor, filters, "regency", limit=1)

    return {
        "filters": filters,
        "total_geocoded_content": int(row[0] or 0),
        "matched": int(row[1] or 0),
        "partial_match": int(row[2] or 0),
        "top_province": top_province[0] if top_province else None,
        "top_regency": top_regency[0] if top_regency else None,
    }


def list_regions(
    filters: GeoIntelligenceFilterParams,
    *,
    level: str,
    limit: int,
) -> list[dict[str, Any]]:
    with db_connection() as connection:
        with connection.cursor() as cursor:
            return _fetch_regions(cursor, filters, level, limit=limit)


def list_points(
    filters: GeoIntelligenceFilterParams,
    *,
    limit: int,
    north: float | None = None,
    south: float | None = None,
    east: float | None = None,
    west: float | None = None,
) -> list[dict[str, Any]]:
    cte, params = _filtered_geo_cte(filters)
    clauses = [
        "latitude is not null",
        "longitude is not null",
        "map_resolution in ('POI', 'STREET', 'VILLAGE', 'DISTRICT', 'REGENCY_CITY', 'PROVINCE')",
    ]
    if north is not None:
        clauses.append("latitude <= %s")
        params.append(north)
    if south is not None:
        clauses.append("latitude >= %s")
        params.append(south)
    if east is not None:
        clauses.append("longitude <= %s")
        params.append(east)
    if west is not None:
        clauses.append("longitude >= %s")
        params.append(west)
    params.append(limit)

    with db_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                cte
                + f"""
                select
                    social_content_id,
                    canonical_name,
                    latitude,
                    longitude,
                    map_resolution,
                    coordinate_accuracy,
                    status,
                    province,
                    regency,
                    primary_topic,
                    subtopic
                from filtered_geo
                where {" and ".join(clauses)}
                order by
                    case map_resolution
                        when 'POI' then 1
                        when 'STREET' then 2
                        when 'VILLAGE' then 3
                        when 'DISTRICT' then 4
                        when 'REGENCY_CITY' then 5
                        when 'PROVINCE' then 6
                        else 99
                    end,
                    processed_at desc nulls last,
                    social_content_id desc
                limit %s
                """,
                params,
            )
            rows = cursor.fetchall()

    return [
        {
            "social_content_id": int(row[0]),
            "canonical_name": row[1],
            "latitude": float(row[2]),
            "longitude": float(row[3]),
            "map_resolution": row[4],
            "coordinate_accuracy": row[5],
            "status": row[6],
            "province": row[7],
            "regency": row[8],
            "primary_topic": row[9],
            "subtopic": row[10],
        }
        for row in rows
    ]


def _fetch_regions(
    cursor: Any,
    filters: GeoIntelligenceFilterParams,
    level: str,
    *,
    limit: int,
) -> list[dict[str, Any]]:
    fields = REGION_FIELDS[level]
    code_field = fields["code"]
    name_field = fields["name"]
    parent_field = fields["parent"]
    cte, params = _filtered_geo_cte(filters)
    params.append(limit)
    cursor.execute(
        cte
        + f"""
        select
            {code_field} as region_code,
            coalesce(min(nullif(btrim({name_field}), '')), {code_field}) as region_name,
            {parent_field} as parent_code,
            count(*)::integer as content_count,
            count(distinct issue_id) filter (where issue_id is not null)::integer as issue_count,
            avg(latitude) filter (where latitude is not null)::double precision as latitude,
            avg(longitude) filter (where longitude is not null)::double precision as longitude
        from filtered_geo
        where {code_field} is not null
        group by {code_field}, {parent_field}
        order by content_count desc, issue_count desc, region_name asc
        limit %s
        """,
        params,
    )
    return [_region_from_row(row) for row in cursor.fetchall()]


def _filtered_geo_cte(filters: GeoIntelligenceFilterParams) -> tuple[str, list[Any]]:
    clauses = [
        "g.status in ('MATCHED', 'PARTIAL_MATCH')",
        "coalesce(g.country, 'Indonesia') = 'Indonesia'",
        "(g.province_code is not null or g.regency_code is not null or (g.latitude is not null and g.longitude is not null))",
    ]
    params: list[Any] = []
    if filters.start_date is not None:
        clauses.append("c.published_at >= %s::date")
        params.append(filters.start_date)
    if filters.end_date is not None:
        clauses.append("c.published_at < (%s::date + interval '1 day')")
        params.append(filters.end_date)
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
        clauses.append("ass.issue_id = %s")
        params.append(filters.issue_id)

    return (
        f"""
        with latest_issue_assignment as (
            select distinct on (a.social_content_id)
                a.social_content_id,
                a.issue_id,
                a.assignment_status
            from social_content_issue_assignments a
            order by a.social_content_id, a.updated_at desc, a.id desc
        ),
        filtered_geo as (
            select
                g.social_content_id,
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
                g.latitude,
                g.longitude,
                g.map_resolution,
                g.coordinate_accuracy,
                g.processed_at,
                c.platform,
                c.published_at,
                e.primary_topic,
                e.subtopic,
                ass.issue_id
            from social_content_geo_normalizations g
            join social_contents c
              on c.id = g.social_content_id
            left join social_content_enrichments e
              on e.id = g.content_enrichment_id
            left join latest_issue_assignment ass
              on ass.social_content_id = g.social_content_id
             and ass.assignment_status = 'ASSIGNED'
            where {" and ".join(clauses)}
        )
        """,
        params,
    )


def _region_from_row(row: tuple[Any, ...]) -> dict[str, Any]:
    return {
        "region_code": str(row[0]),
        "region_name": str(row[1]),
        "parent_code": str(row[2]) if row[2] is not None else None,
        "content_count": int(row[3] or 0),
        "issue_count": int(row[4] or 0),
        "latitude": float(row[5]) if row[5] is not None else None,
        "longitude": float(row[6]) if row[6] is not None else None,
    }


def _clean_string(value: str | None) -> str | None:
    cleaned = (value or "").strip()
    if not cleaned or cleaned.lower() in {"all", "semua"}:
        return None
    return cleaned
