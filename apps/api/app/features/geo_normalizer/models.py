from __future__ import annotations

from dataclasses import asdict, dataclass
from enum import StrEnum
from typing import Protocol, Sequence


class GeoType(StrEnum):
    ADMIN = "ADMIN"
    STREET = "STREET"
    PLACE = "PLACE"
    POI = "POI"
    NATURAL = "NATURAL"
    MULTI_LOCATION = "MULTI_LOCATION"
    FOREIGN = "FOREIGN"
    UNKNOWN = "UNKNOWN"
    NOT_GEOGRAPHIC = "NOT_GEOGRAPHIC"


class GeoStatus(StrEnum):
    MATCHED = "MATCHED"
    PARTIAL_MATCH = "PARTIAL_MATCH"
    AMBIGUOUS = "AMBIGUOUS"
    UNRESOLVED = "UNRESOLVED"
    FOREIGN = "FOREIGN"
    MULTI_LOCATION = "MULTI_LOCATION"
    NOT_GEOGRAPHIC = "NOT_GEOGRAPHIC"


@dataclass(frozen=True)
class AdminRegion:
    code: str
    name: str
    name_normalized: str
    level: int
    region_type: str
    parent_code: str | None = None


@dataclass(frozen=True)
class AdminMatch:
    region: AdminRegion
    match_method: str
    confidence: float
    similarity: float | None = None


@dataclass(frozen=True)
class AdminMatchOutcome:
    status: GeoStatus
    match: AdminMatch | None
    candidates: list[AdminMatch]


@dataclass(frozen=True)
class OsmFeature:
    feature_kind: GeoType
    osm_id: int
    name: str
    name_normalized: str
    category: str | None = None
    subcategory: str | None = None
    osm_type: str | None = None
    latitude: float | None = None
    longitude: float | None = None
    geometry_geojson: str | None = None


@dataclass(frozen=True)
class OsmMatch:
    feature: OsmFeature
    match_method: str
    confidence: float
    similarity: float | None = None


@dataclass(frozen=True)
class OsmMatchOutcome:
    status: GeoStatus
    match: OsmMatch | None
    candidates: list[OsmMatch]


@dataclass(frozen=True)
class ParsedLocation:
    raw: str
    normalized: str
    geo_type: GeoType
    parts: list[str]
    entity: str
    context_parts: list[str]


@dataclass(frozen=True)
class StreetParts:
    raw: str
    street_query: str
    street_display: str
    context_parts: list[str]
    km: str | None = None
    number: str | None = None


@dataclass(frozen=True)
class NormalizedGeoResult:
    raw_location: str
    geo_type: GeoType
    country: str | None = None
    province_code: str | None = None
    province: str | None = None
    regency_code: str | None = None
    regency: str | None = None
    district_code: str | None = None
    district: str | None = None
    village_code: str | None = None
    village: str | None = None
    street: str | None = None
    street_km: str | None = None
    street_number: str | None = None
    matched_name: str | None = None
    matched_code: str | None = None
    osm_id: int | None = None
    latitude: float | None = None
    longitude: float | None = None
    match_method: str | None = None
    confidence: float = 0.0
    status: GeoStatus = GeoStatus.UNRESOLVED
    ambiguity_count: int = 0

    def to_dict(self) -> dict[str, object]:
        payload = asdict(self)
        payload["geo_type"] = self.geo_type.value
        payload["status"] = self.status.value
        return payload


class GeoReferenceRepository(Protocol):
    def find_admin_by_normalized(
        self,
        normalized_names: Sequence[str],
        *,
        parent_code: str | None = None,
        levels: Sequence[int] | None = None,
        limit: int = 20,
    ) -> list[AdminRegion]:
        ...

    def find_admin_alias(
        self,
        alias_normalized: str,
        *,
        parent_code: str | None = None,
        levels: Sequence[int] | None = None,
        limit: int = 20,
    ) -> list[AdminRegion]:
        ...

    def find_admin_fuzzy(
        self,
        query_normalized: str,
        *,
        parent_code: str | None = None,
        levels: Sequence[int] | None = None,
        limit: int = 10,
    ) -> list[tuple[AdminRegion, float]]:
        ...

    def get_admin_hierarchy(self, region_code: str) -> list[AdminRegion]:
        ...

    def find_osm_by_normalized(
        self,
        feature_kind: GeoType,
        normalized_names: Sequence[str],
        *,
        context_region_code: str | None = None,
        limit: int = 20,
    ) -> list[OsmFeature]:
        ...

    def find_osm_fuzzy(
        self,
        feature_kind: GeoType,
        query_normalized: str,
        *,
        context_region_code: str | None = None,
        limit: int = 10,
    ) -> list[tuple[OsmFeature, float]]:
        ...
