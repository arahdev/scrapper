from __future__ import annotations

import csv
from dataclasses import dataclass
from functools import lru_cache
from importlib.resources import files
from typing import Any, Mapping, Protocol

from app.features.geo_normalizer.models import GeoStatus, GeoType

MAP_RESOLUTION_PRIORITY = {
    "POI": 1,
    "STREET": 2,
    "VILLAGE": 3,
    "DISTRICT": 4,
    "REGENCY_CITY": 5,
    "PROVINCE": 6,
    "COUNTRY": 7,
}

ADMIN_RESOLUTION_BY_FIELD = (
    ("village_code", "VILLAGE"),
    ("district_code", "DISTRICT"),
    ("regency_code", "REGENCY_CITY"),
    ("province_code", "PROVINCE"),
)

OSM_GEO_TYPES = {
    GeoType.POI.value,
    GeoType.NATURAL.value,
    GeoType.PLACE.value,
    GeoType.STREET.value,
}


@dataclass(frozen=True)
class MapCoordinate:
    latitude: float
    longitude: float
    map_resolution: str
    coordinate_source: str
    coordinate_accuracy: str


@dataclass(frozen=True)
class GeoNormalizationMapRecord:
    id: int
    status: str
    geo_type: str | None = None
    geo_reference_id: str | None = None
    country: str | None = None
    province_code: str | None = None
    regency_code: str | None = None
    district_code: str | None = None
    village_code: str | None = None
    latitude: float | None = None
    longitude: float | None = None
    map_resolution: str | None = None
    coordinate_source: str | None = None
    coordinate_accuracy: str | None = None


@dataclass(frozen=True)
class MapBackfillSummary:
    selected: int
    resolved: int
    updated: int
    skipped: int
    failed: int
    dry_run: bool = False


class CoordinateResolver(Protocol):
    def resolve_osm_coordinate(self, osm_id: int, geo_type: str | None) -> MapCoordinate | None:
        ...

    def resolve_admin_coordinate(self, region_codes: list[tuple[str, str]]) -> MapCoordinate | None:
        ...

    def resolve_country_coordinate(self, country: str | None) -> MapCoordinate | None:
        ...


class PostgisCoordinateResolver:
    def __init__(self, connection: Any) -> None:
        self.connection = connection

    def resolve_osm_coordinate(self, osm_id: int, geo_type: str | None) -> MapCoordinate | None:
        for candidate_geo_type in _osm_geo_type_candidates(geo_type):
            point = self._fetch_osm_point(osm_id, candidate_geo_type)
            if point is None:
                continue
            latitude, longitude = point
            if candidate_geo_type == GeoType.STREET.value:
                return MapCoordinate(latitude, longitude, "STREET", "OSM", "REPRESENTATIVE")
            return MapCoordinate(latitude, longitude, "POI", "OSM", "EXACT")
        return None

    def resolve_admin_coordinate(self, region_codes: list[tuple[str, str]]) -> MapCoordinate | None:
        valid_region_codes = [(code, resolution) for code, resolution in region_codes if code]
        if not valid_region_codes:
            return None

        codes = [code for code, _resolution in valid_region_codes]
        resolution_by_code = {code: resolution for code, resolution in valid_region_codes}
        with self.connection.cursor() as cursor:
            cursor.execute(
                """
                with requested(region_code, position) as (
                    select region_code, position
                    from unnest(%s::text[]) with ordinality as request(region_code, position)
                )
                select b.region_code,
                       ST_Y(ST_PointOnSurface(b.geometry)) as latitude,
                       ST_X(ST_PointOnSurface(b.geometry)) as longitude
                from requested r
                join admin_region_boundaries b
                  on b.region_code = r.region_code
                where b.geometry is not null
                  and not ST_IsEmpty(b.geometry)
                order by r.position
                limit 1
                """,
                (codes,),
            )
            row = cursor.fetchone()
        if row is None:
            return None
        region_code = str(row[0])
        return MapCoordinate(
            float(row[1]),
            float(row[2]),
            resolution_by_code[region_code],
            "ADMIN_BOUNDARY",
            "REPRESENTATIVE",
        )

    def resolve_country_coordinate(self, country: str | None) -> MapCoordinate | None:
        return country_coordinate(country)

    def _fetch_osm_point(self, osm_id: int, geo_type: str) -> tuple[float, float] | None:
        table = _osm_table_for_geo_type(geo_type)
        if table is None:
            return None
        with self.connection.cursor() as cursor:
            cursor.execute(
                f"""
                select coalesce(centroid_lat, ST_Y(ST_PointOnSurface(geometry))) as latitude,
                       coalesce(centroid_lon, ST_X(ST_PointOnSurface(geometry))) as longitude
                from {table}
                where osm_id = %s
                  and geometry is not null
                order by id
                limit 1
                """,
                (osm_id,),
            )
            row = cursor.fetchone()
        if row is None or row[0] is None or row[1] is None:
            return None
        return float(row[0]), float(row[1])


def apply_map_coordinate(
    payload: dict[str, Any],
    coordinate: MapCoordinate | None,
) -> dict[str, Any]:
    if coordinate is None:
        return payload
    payload["latitude"] = coordinate.latitude
    payload["longitude"] = coordinate.longitude
    payload["map_resolution"] = coordinate.map_resolution
    payload["coordinate_source"] = coordinate.coordinate_source
    payload["coordinate_accuracy"] = coordinate.coordinate_accuracy
    return payload


def resolve_payload_map_coordinate(
    payload: Mapping[str, Any],
    resolver: CoordinateResolver | None,
) -> MapCoordinate | None:
    status = _text(payload.get("status"))
    if status in {"AMBIGUOUS", "UNRESOLVED", "ERROR", "MULTI_LOCATION", "NOT_GEOGRAPHIC"}:
        return None
    if status == "FOREIGN":
        return resolver.resolve_country_coordinate(_text(payload.get("country"))) if resolver is not None else None

    geo_type = _text(payload.get("geo_type"))
    if status == GeoStatus.MATCHED.value:
        primary_coordinate = _matched_primary_coordinate(payload, geo_type, resolver)
        if primary_coordinate is not None:
            return primary_coordinate
        coordinate = _admin_coordinate(payload, resolver, approximate=False)
        if coordinate is not None:
            return coordinate
        return resolver.resolve_country_coordinate(_text(payload.get("country"))) if resolver is not None else None

    if status == GeoStatus.PARTIAL_MATCH.value:
        coordinate = _admin_coordinate(payload, resolver, approximate=True)
        if coordinate is not None:
            return coordinate
        return resolver.resolve_country_coordinate(_text(payload.get("country"))) if resolver is not None else None

    return None


def resolve_record_map_coordinate(
    record: GeoNormalizationMapRecord,
    resolver: CoordinateResolver,
) -> MapCoordinate | None:
    payload = {
        "status": record.status,
        "geo_type": record.geo_type,
        "geo_reference_id": record.geo_reference_id,
        "country": record.country,
        "province_code": record.province_code,
        "regency_code": record.regency_code,
        "district_code": record.district_code,
        "village_code": record.village_code,
        "latitude": record.latitude,
        "longitude": record.longitude,
    }
    return resolve_payload_map_coordinate(payload, resolver)


def should_update_coordinate(
    existing_map_resolution: str | None,
    new_map_resolution: str,
    *,
    force: bool = False,
) -> bool:
    if force:
        return True
    existing_rank = MAP_RESOLUTION_PRIORITY.get(existing_map_resolution or "", 99)
    new_rank = MAP_RESOLUTION_PRIORITY.get(new_map_resolution, 99)
    return new_rank < existing_rank


def should_update_record_coordinate(
    record: GeoNormalizationMapRecord,
    coordinate: MapCoordinate,
    *,
    force: bool = False,
) -> bool:
    if force:
        return True
    if (
        record.latitude is None
        or record.longitude is None
        or record.map_resolution is None
        or record.coordinate_source is None
        or record.coordinate_accuracy is None
    ):
        return True
    return should_update_coordinate(record.map_resolution, coordinate.map_resolution)


def country_coordinate(country: str | None) -> MapCoordinate | None:
    if not country:
        return None
    row = _country_coordinate_lookup().get(_normalize_text(country))
    if row is None:
        return None
    return MapCoordinate(
        float(row["latitude"]),
        float(row["longitude"]),
        "COUNTRY",
        "GEO_REFERENCE",
        str(row.get("coordinate_accuracy") or "APPROXIMATE"),
    )


def _matched_primary_coordinate(
    payload: Mapping[str, Any],
    geo_type: str | None,
    resolver: CoordinateResolver | None,
) -> MapCoordinate | None:
    latitude = _float_or_none(payload.get("latitude"))
    longitude = _float_or_none(payload.get("longitude"))
    if latitude is not None and longitude is not None and geo_type in {
        GeoType.POI.value,
        GeoType.NATURAL.value,
        GeoType.PLACE.value,
    }:
        return MapCoordinate(latitude, longitude, "POI", "OSM", "EXACT")
    if latitude is not None and longitude is not None and geo_type == GeoType.STREET.value:
        return MapCoordinate(latitude, longitude, "STREET", "OSM", "REPRESENTATIVE")

    osm_id = _int_or_none(payload.get("geo_reference_id"))
    if resolver is not None and osm_id is not None and _is_probable_osm_payload(payload, geo_type):
        coordinate = resolver.resolve_osm_coordinate(osm_id, geo_type)
        if coordinate is not None:
            return coordinate
    return None


def _admin_coordinate(
    payload: Mapping[str, Any],
    resolver: CoordinateResolver | None,
    *,
    approximate: bool,
) -> MapCoordinate | None:
    if resolver is None:
        return None
    coordinate = resolver.resolve_admin_coordinate(_admin_region_codes(payload))
    if coordinate is None or not approximate:
        return coordinate
    return MapCoordinate(
        coordinate.latitude,
        coordinate.longitude,
        coordinate.map_resolution,
        coordinate.coordinate_source,
        "APPROXIMATE",
    )


def _admin_region_codes(payload: Mapping[str, Any]) -> list[tuple[str, str]]:
    return [
        (str(payload.get(field) or ""), resolution)
        for field, resolution in ADMIN_RESOLUTION_BY_FIELD
        if payload.get(field)
    ]


def _is_probable_osm_payload(payload: Mapping[str, Any], geo_type: str | None) -> bool:
    if geo_type in OSM_GEO_TYPES:
        return True
    geo_reference_id = _text(payload.get("geo_reference_id"))
    if not geo_reference_id:
        return False
    admin_codes = {code for code, _resolution in _admin_region_codes(payload)}
    return geo_reference_id not in admin_codes


def _osm_geo_type_candidates(geo_type: str | None) -> list[str]:
    if geo_type in OSM_GEO_TYPES:
        return [geo_type]
    return [GeoType.POI.value, GeoType.NATURAL.value, GeoType.STREET.value, GeoType.PLACE.value]


def _osm_table_for_geo_type(geo_type: str) -> str | None:
    if geo_type == GeoType.STREET.value:
        return "osm_streets"
    if geo_type == GeoType.POI.value:
        return "osm_pois"
    if geo_type == GeoType.NATURAL.value:
        return "osm_natural_features"
    if geo_type == GeoType.PLACE.value:
        return "osm_places"
    return None


def _text(value: object) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def _float_or_none(value: object) -> float | None:
    if value is None:
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _int_or_none(value: object) -> int | None:
    if value is None:
        return None
    try:
        return int(str(value))
    except (TypeError, ValueError):
        return None


def _normalize_text(value: str) -> str:
    return " ".join(value.casefold().strip().split())


@lru_cache(maxsize=1)
def _country_coordinate_lookup() -> dict[str, dict[str, str]]:
    path = files("app.features.geo_normalizer.data").joinpath("country_coordinates.csv")
    lookup: dict[str, dict[str, str]] = {}
    with path.open(newline="", encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            country = _normalize_text(row.get("country") or "")
            if country:
                lookup[country] = row
    return lookup
