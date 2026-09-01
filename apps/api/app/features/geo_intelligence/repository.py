from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from math import ceil
from typing import Any

from app.db import db_connection, geo_reference_connection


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
                    count(*) filter (where status = 'PARTIAL_MATCH')::integer,
                    count(*) filter (where status = 'AMBIGUOUS')::integer,
                    count(distinct coalesce(village_code, district_code, regency_code, province_code))
                        filter (where coalesce(village_code, district_code, regency_code, province_code) is not null)::integer,
                    count(distinct issue_id) filter (where issue_id is not null)::integer
                from filtered_geo
                """,
                params,
            )
            row = cursor.fetchone() or (0, 0, 0, 0, 0, 0)

            top_province = _fetch_regions(cursor, filters, "province", limit=1)
            top_regency = _fetch_regions(cursor, filters, "regency", limit=1)

    return {
        "filters": filters,
        "total_geocoded_content": int(row[0] or 0),
        "matched": int(row[1] or 0),
        "partial_match": int(row[2] or 0),
        "ambiguous": int(row[3] or 0),
        "region_count": int(row[4] or 0),
        "issue_count": int(row[5] or 0),
        "top_province": top_province[0] if top_province else None,
        "top_regency": top_regency[0] if top_regency else None,
    }


def list_regions(
    filters: GeoIntelligenceFilterParams,
    *,
    level: str,
    limit: int,
    parent_code: str | None = None,
    search: str | None = None,
) -> list[dict[str, Any]]:
    with db_connection() as connection:
        with connection.cursor() as cursor:
            return _fetch_regions(cursor, filters, level, limit=limit, parent_code=parent_code, search=search)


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
        "status = 'MATCHED'",
        "canonical_name is not null",
        "coordinate_source = 'OSM'",
        "map_resolution in ('POI', 'STREET')",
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


def list_contents(
    filters: GeoIntelligenceFilterParams,
    *,
    level: str,
    region_code: str,
    page: int,
    page_size: int,
) -> dict[str, Any]:
    fields = REGION_FIELDS[level]
    code_field = fields["code"]
    offset = (page - 1) * page_size
    cte, params = _filtered_geo_cte(filters)

    with db_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                cte
                + f"""
                select count(*)::integer
                from filtered_geo
                where {code_field} = %s
                """,
                [*params, region_code],
            )
            total_items = int((cursor.fetchone() or (0,))[0] or 0)

            cursor.execute(
                cte
                + f"""
                select
                    social_content_id,
                    platform,
                    author_username,
                    caption,
                    published_at,
                    content_url,
                    content_type,
                    media_type,
                    media_url,
                    like_count,
                    comment_count,
                    share_count,
                    view_count,
                    repost_count,
                    primary_topic,
                    subtopic,
                    main_entity,
                    main_event,
                    event_date,
                    enrichment_status,
                    issue_id,
                    issue_name,
                    issue_scope,
                    issue_status,
                    issue_assignment_status,
                    status as geo_status
                from filtered_geo
                where {code_field} = %s
                order by published_at desc nulls last, social_content_id desc
                limit %s offset %s
                """,
                [*params, region_code, page_size, offset],
            )
            rows = cursor.fetchall()

    return {
        "items": [_content_from_row(row) for row in rows],
        "total": total_items,
        "total_items": total_items,
        "page": page,
        "page_size": page_size,
        "total_pages": ceil(total_items / page_size) if total_items else 0,
    }


def _fetch_regions(
    cursor: Any,
    filters: GeoIntelligenceFilterParams,
    level: str,
    *,
    limit: int,
    parent_code: str | None = None,
    search: str | None = None,
) -> list[dict[str, Any]]:
    fields = REGION_FIELDS[level]
    code_field = fields["code"]
    name_field = fields["name"]
    parent_field = fields["parent"]
    cte, params = _filtered_geo_cte(filters)
    where_clauses = [f"{code_field} is not null"]
    if parent_code:
        where_clauses.append(f"{parent_field} = %s")
        params.append(parent_code)
    if search:
        search_fields = _region_search_fields(level)
        where_clauses.append("(" + " or ".join(f"{field} ilike %s" for field in search_fields) + ")")
        params.extend([f"%{search}%"] * len(search_fields))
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
            count(*) filter (where status = 'MATCHED')::integer as matched_count,
            count(*) filter (where status = 'PARTIAL_MATCH')::integer as partial_match_count,
            count(*) filter (where status = 'AMBIGUOUS')::integer as ambiguous_count
        from filtered_geo
        where {" and ".join(where_clauses)}
        group by {code_field}, {parent_field}
        order by content_count desc, issue_count desc, region_name asc
        limit %s
        """,
        params,
    )
    return _attach_boundary_payload([_region_from_row(row) for row in cursor.fetchall()])


def _region_search_fields(level: str) -> list[str]:
    if level == "province":
        return ["province"]
    if level == "regency":
        return ["province", "regency"]
    if level == "district":
        return ["province", "regency", "district"]
    return ["province", "regency", "district", "village"]


def _filtered_geo_cte(filters: GeoIntelligenceFilterParams) -> tuple[str, list[Any]]:
    clauses = [
        "g.status in ('MATCHED', 'PARTIAL_MATCH', 'AMBIGUOUS')",
        "coalesce(g.country, 'Indonesia') = 'Indonesia'",
        """
        (
            g.province_code is not null
            or g.regency_code is not null
            or g.district_code is not null
            or g.village_code is not null
            or (g.latitude is not null and g.longitude is not null)
        )
        """,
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
                g.coordinate_source,
                g.map_resolution,
                g.coordinate_accuracy,
                g.processed_at,
                c.platform,
                c.author_username,
                c.caption,
                c.content_url,
                c.content_type,
                c.media_type,
                c.media_url,
                c.like_count,
                c.comment_count,
                c.share_count,
                c.view_count,
                c.repost_count,
                c.published_at,
                e.primary_topic,
                e.subtopic,
                e.main_entity,
                e.main_event,
                e.event_date,
                e.enrichment_status,
                ass.issue_id,
                si.name as issue_name,
                si.issue_scope,
                si.status as issue_status,
                ass.assignment_status as issue_assignment_status
            from social_content_geo_normalizations g
            join social_contents c
              on c.id = g.social_content_id
            left join social_content_enrichments e
              on e.id = g.content_enrichment_id
            left join latest_issue_assignment ass
              on ass.social_content_id = g.social_content_id
             and ass.assignment_status = 'ASSIGNED'
            left join social_issues si
              on si.id = ass.issue_id
             and si.status <> 'DELETED'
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
        "matched_count": int(row[5] or 0),
        "partial_match_count": int(row[6] or 0),
        "ambiguous_count": int(row[7] or 0),
        "latitude": None,
        "longitude": None,
        "boundary_geojson": None,
    }


def _content_from_row(row: tuple[Any, ...]) -> dict[str, Any]:
    return {
        "id": int(row[0]),
        "platform": row[1],
        "author_username": row[2],
        "caption": row[3],
        "published_at": row[4],
        "content_url": row[5],
        "content_type": row[6],
        "media_type": row[7],
        "media_url": row[8],
        "like_count": row[9],
        "comment_count": row[10],
        "share_count": row[11],
        "view_count": row[12],
        "repost_count": row[13],
        "primary_topic": row[14],
        "subtopic": row[15],
        "main_entity": row[16],
        "main_event": row[17],
        "event_date": row[18],
        "enrichment_status": row[19],
        "issue_id": row[20],
        "issue_name": row[21],
        "issue_scope": row[22],
        "issue_status": row[23],
        "issue_assignment_status": row[24],
        "geo_status": row[25],
    }


def _attach_boundary_payload(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    if not items:
        return items

    boundary_lookup = _fetch_boundary_payload([str(item["region_code"]) for item in items])
    for item in items:
        boundary = boundary_lookup.get(str(item["region_code"]))
        if boundary is None:
            continue
        if item["region_name"] == item["region_code"] and boundary["region_name"]:
            item["region_name"] = boundary["region_name"]
        item["latitude"] = boundary["latitude"]
        item["longitude"] = boundary["longitude"]
        item["boundary_geojson"] = boundary["boundary_geojson"]
    return items


def _fetch_boundary_payload(region_codes: list[str]) -> dict[str, dict[str, Any]]:
    if not region_codes:
        return {}

    with geo_reference_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                with requested(region_code, position) as (
                    select region_code, position
                    from unnest(%s::text[]) with ordinality as request(region_code, position)
                )
                select
                    r.region_code,
                    ar.name,
                    ST_Y(ST_PointOnSurface(r.geometry)) as latitude,
                    ST_X(ST_PointOnSurface(r.geometry)) as longitude,
                    ST_AsGeoJSON(r.geometry, 5)::text as boundary_geojson
                from requested req
                join admin_region_boundaries r
                  on r.region_code = req.region_code
                left join admin_regions ar
                  on ar.code = r.region_code
                where r.geometry is not null
                  and not ST_IsEmpty(r.geometry)
                order by req.position
                """,
                (region_codes,),
            )
            rows = cursor.fetchall()

    return {
        str(row[0]): {
            "region_name": str(row[1]) if row[1] is not None else None,
            "latitude": float(row[2]) if row[2] is not None else None,
            "longitude": float(row[3]) if row[3] is not None else None,
            "boundary_geojson": row[4],
        }
        for row in rows
    }


def _clean_string(value: str | None) -> str | None:
    cleaned = (value or "").strip()
    if not cleaned or cleaned.lower() in {"all", "semua"}:
        return None
    return cleaned
