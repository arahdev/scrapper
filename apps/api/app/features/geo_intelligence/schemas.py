from __future__ import annotations

from datetime import date
from typing import Literal

from pydantic import BaseModel, Field


GeoRegionLevel = Literal["province", "regency", "district", "village"]
GeoMapResolution = Literal["POI", "STREET", "VILLAGE", "DISTRICT", "REGENCY_CITY", "PROVINCE", "COUNTRY"]
GeoCoordinateAccuracy = Literal["EXACT", "REPRESENTATIVE", "APPROXIMATE"]
GeoMapStatus = Literal["MATCHED", "PARTIAL_MATCH"]


class GeoIntelligenceFilters(BaseModel):
    start_date: date | None = None
    end_date: date | None = None
    platform: str | None = None
    primary_topic: str | None = None
    subtopic: str | None = None
    issue_id: int | None = None


class GeoRegionItem(BaseModel):
    region_code: str
    region_name: str
    parent_code: str | None = None
    content_count: int = 0
    issue_count: int = 0
    matched_count: int = 0
    partial_match_count: int = 0
    ambiguous_count: int = 0
    latitude: float | None = None
    longitude: float | None = None
    boundary_geojson: str | None = None


class GeoIntelligenceSummary(BaseModel):
    filters: GeoIntelligenceFilters
    total_geocoded_content: int = 0
    matched: int = 0
    partial_match: int = 0
    ambiguous: int = 0
    top_province: GeoRegionItem | None = None
    top_regency: GeoRegionItem | None = None


class GeoRegionsResponse(BaseModel):
    filters: GeoIntelligenceFilters
    level: GeoRegionLevel
    items: list[GeoRegionItem]


class GeoPointItem(BaseModel):
    social_content_id: int
    canonical_name: str | None = None
    latitude: float
    longitude: float
    map_resolution: GeoMapResolution | None = None
    coordinate_accuracy: GeoCoordinateAccuracy | None = None
    status: GeoMapStatus
    province: str | None = None
    regency: str | None = None
    primary_topic: str | None = None
    subtopic: str | None = None


class GeoPointsResponse(BaseModel):
    filters: GeoIntelligenceFilters
    items: list[GeoPointItem]
    limit: int
