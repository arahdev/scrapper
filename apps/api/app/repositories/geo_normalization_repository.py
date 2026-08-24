from __future__ import annotations

import json
from datetime import date
from typing import Any, Mapping

from app.db import db_connection
from app.geo.map_coordinates import GeoNormalizationMapRecord, MapCoordinate
from app.geo.normalization import GeoNormalizationCandidate

PAYLOAD_COLUMNS = (
    "social_content_id",
    "content_enrichment_id",
    "location_raw",
    "location_context",
    "account_geo_context",
    "geo_type",
    "status",
    "canonical_name",
    "geo_reference_id",
    "country",
    "province_code",
    "province",
    "regency_code",
    "regency",
    "district_code",
    "district",
    "village_code",
    "village",
    "latitude",
    "longitude",
    "match_method",
    "match_score",
    "normalizer_version",
    "error_message",
    "processed_at",
    "map_resolution",
    "coordinate_source",
    "coordinate_accuracy",
)


def list_geo_normalization_candidates(
    *,
    limit: int,
    normalizer_version: str,
    since: date | None = None,
    status: str | None = None,
    force: bool = False,
    content_ids: list[int] | None = None,
) -> list[GeoNormalizationCandidate]:
    if limit <= 0:
        return []

    where_clauses = [
        "e.location is not null",
        "btrim(e.location) <> ''",
    ]
    params: list[object] = []
    if since is not None:
        where_clauses.append("e.processed_at >= %s::date")
        params.append(since)
    if status:
        where_clauses.append("e.enrichment_status = %s")
        params.append(status.strip().upper())
    if content_ids is not None:
        if not content_ids:
            return []
        where_clauses.append("e.social_content_id = any(%s::bigint[])")
        params.append(content_ids)
    if not force:
        where_clauses.append(
            """
            not exists (
                select 1
                from social_content_geo_normalizations g
                where g.content_enrichment_id = e.id
                  and g.normalizer_version = %s
            )
            """
        )
        params.append(normalizer_version)
    params.append(limit)

    with db_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                f"""
                select e.social_content_id,
                       e.id as content_enrichment_id,
                       btrim(e.location) as location_raw,
                       nullif(btrim(e.location_context), '') as location_context,
                       to_jsonb(ta) -> 'geo_context' as account_geo_context
                from social_content_enrichments e
                join social_contents c
                  on c.id = e.social_content_id
                left join social_target_accounts ta
                  on ta.id = c.target_account_id
                 and ta.platform = c.platform
                where {" and ".join(where_clauses)}
                order by e.processed_at desc nulls last, e.updated_at desc nulls last, e.social_content_id desc
                limit %s
                """,
                tuple(params),
            )
            rows = cursor.fetchall()

    return [
        GeoNormalizationCandidate(
            social_content_id=int(row[0]),
            content_enrichment_id=int(row[1]),
            location_raw=str(row[2]).strip(),
            location_context=str(row[3]).strip() if row[3] is not None and str(row[3]).strip() else None,
            account_geo_context=row[4],
        )
        for row in rows
        if row and row[2] is not None and str(row[2]).strip()
    ]


def save_geo_normalization_payload(payload: Mapping[str, Any]) -> None:
    values = [_db_value(payload.get(column)) for column in PAYLOAD_COLUMNS]
    with db_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                f"""
                insert into social_content_geo_normalizations (
                    {", ".join(PAYLOAD_COLUMNS)},
                    created_at,
                    updated_at
                ) values (
                    %s, %s, %s, %s, %s::jsonb,
                    %s, %s, %s, %s, %s,
                    %s, %s, %s, %s, %s,
                    %s, %s, %s, %s, %s,
                    %s, %s, %s, %s, %s,
                    %s, %s, %s,
                    now(),
                    now()
                )
                on conflict (content_enrichment_id, normalizer_version) do update
                set social_content_id = excluded.social_content_id,
                    location_raw = excluded.location_raw,
                    location_context = excluded.location_context,
                    account_geo_context = excluded.account_geo_context,
                    geo_type = excluded.geo_type,
                    status = excluded.status,
                    canonical_name = excluded.canonical_name,
                    geo_reference_id = excluded.geo_reference_id,
                    country = excluded.country,
                    province_code = excluded.province_code,
                    province = excluded.province,
                    regency_code = excluded.regency_code,
                    regency = excluded.regency,
                    district_code = excluded.district_code,
                    district = excluded.district,
                    village_code = excluded.village_code,
                    village = excluded.village,
                    latitude = excluded.latitude,
                    longitude = excluded.longitude,
                    match_method = excluded.match_method,
                    match_score = excluded.match_score,
                    error_message = excluded.error_message,
                    processed_at = excluded.processed_at,
                    map_resolution = excluded.map_resolution,
                    coordinate_source = excluded.coordinate_source,
                    coordinate_accuracy = excluded.coordinate_accuracy,
                    updated_at = excluded.updated_at
                """,
                tuple(values),
            )
        connection.commit()


def list_geo_map_candidates(
    *,
    limit: int,
    since: date | None = None,
    status: str | None = None,
    force: bool = False,
) -> list[GeoNormalizationMapRecord]:
    if limit <= 0:
        return []

    where_clauses = [
        "g.status in ('MATCHED', 'PARTIAL_MATCH', 'FOREIGN')",
    ]
    params: list[object] = []
    if since is not None:
        where_clauses.append("g.processed_at >= %s::date")
        params.append(since)
    if status:
        where_clauses.append("g.status = %s")
        params.append(status.strip().upper())
    if not force:
        where_clauses.append(
            """
            (
                g.latitude is null
                or g.longitude is null
                or g.map_resolution is null
                or g.coordinate_source is null
                or g.coordinate_accuracy is null
                or g.map_resolution <> 'POI'
            )
            """
        )
    params.append(limit)

    with db_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                f"""
                select g.id,
                       g.status,
                       g.geo_type,
                       g.geo_reference_id,
                       g.country,
                       g.province_code,
                       g.regency_code,
                       g.district_code,
                       g.village_code,
                       g.latitude,
                       g.longitude,
                       g.map_resolution,
                       g.coordinate_source,
                       g.coordinate_accuracy
                from social_content_geo_normalizations g
                where {" and ".join(where_clauses)}
                order by g.processed_at desc, g.id desc
                limit %s
                """,
                tuple(params),
            )
            rows = cursor.fetchall()
    return [
        GeoNormalizationMapRecord(
            id=int(row[0]),
            status=str(row[1]),
            geo_type=str(row[2]) if row[2] is not None else None,
            geo_reference_id=str(row[3]) if row[3] is not None else None,
            country=str(row[4]) if row[4] is not None else None,
            province_code=str(row[5]) if row[5] is not None else None,
            regency_code=str(row[6]) if row[6] is not None else None,
            district_code=str(row[7]) if row[7] is not None else None,
            village_code=str(row[8]) if row[8] is not None else None,
            latitude=float(row[9]) if row[9] is not None else None,
            longitude=float(row[10]) if row[10] is not None else None,
            map_resolution=str(row[11]) if row[11] is not None else None,
            coordinate_source=str(row[12]) if row[12] is not None else None,
            coordinate_accuracy=str(row[13]) if row[13] is not None else None,
        )
        for row in rows
    ]


def update_geo_map_coordinate(
    normalization_id: int,
    coordinate: MapCoordinate,
    *,
    force: bool = False,
) -> bool:
    with db_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                update social_content_geo_normalizations
                set latitude = %s,
                    longitude = %s,
                    map_resolution = %s,
                    coordinate_source = %s,
                    coordinate_accuracy = %s,
                    updated_at = now()
                where id = %s
                  and (
                    %s
                    or latitude is null
                    or longitude is null
                    or map_resolution is null
                    or coordinate_source is null
                    or coordinate_accuracy is null
                    or case map_resolution
                        when 'POI' then 1
                        when 'STREET' then 2
                        when 'VILLAGE' then 3
                        when 'DISTRICT' then 4
                        when 'REGENCY_CITY' then 5
                        when 'PROVINCE' then 6
                        when 'COUNTRY' then 7
                        else 99
                      end > case %s
                        when 'POI' then 1
                        when 'STREET' then 2
                        when 'VILLAGE' then 3
                        when 'DISTRICT' then 4
                        when 'REGENCY_CITY' then 5
                        when 'PROVINCE' then 6
                        when 'COUNTRY' then 7
                        else 99
                      end
                  )
                """,
                (
                    coordinate.latitude,
                    coordinate.longitude,
                    coordinate.map_resolution,
                    coordinate.coordinate_source,
                    coordinate.coordinate_accuracy,
                    normalization_id,
                    force,
                    coordinate.map_resolution,
                ),
            )
            updated = cursor.rowcount > 0
        connection.commit()
    return updated


def _db_value(value: object) -> object:
    if isinstance(value, (dict, list)):
        return json.dumps(value, ensure_ascii=False)
    return value
