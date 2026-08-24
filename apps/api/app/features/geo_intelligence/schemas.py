from __future__ import annotations

from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel

from app.features.content_enrichment.schemas import ContentEnrichmentStatus
from app.features.shared.platforms import PlatformName


GeoRegionLevel = Literal["province", "regency", "district", "village"]
GeoMapResolution = Literal["POI", "STREET", "VILLAGE", "DISTRICT", "REGENCY_CITY", "PROVINCE", "COUNTRY"]
GeoCoordinateAccuracy = Literal["EXACT", "REPRESENTATIVE", "APPROXIMATE"]
GeoMapStatus = Literal["MATCHED", "PARTIAL_MATCH"]
GeoRegionalStatus = Literal["MATCHED", "PARTIAL_MATCH", "AMBIGUOUS"]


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
    region_count: int = 0
    issue_count: int = 0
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


class GeoContentItem(BaseModel):
    id: int
    platform: PlatformName
    author_username: str | None = None
    caption: str | None = None
    published_at: datetime | None = None
    content_url: str
    content_type: str | None = None
    media_type: str | None = None
    media_url: str | None = None
    like_count: int | None = None
    comment_count: int | None = None
    share_count: int | None = None
    view_count: int | None = None
    repost_count: int | None = None
    primary_topic: str | None = None
    subtopic: str | None = None
    main_entity: str | None = None
    main_event: str | None = None
    event_date: date | None = None
    enrichment_status: ContentEnrichmentStatus
    issue_id: int | None = None
    issue_name: str | None = None
    issue_scope: str | None = None
    issue_status: str | None = None
    issue_assignment_status: str | None = None
    geo_status: GeoRegionalStatus


class GeoContentsResponse(BaseModel):
    filters: GeoIntelligenceFilters
    level: GeoRegionLevel
    region_code: str
    items: list[GeoContentItem]
    total: int
    total_items: int
    page: int
    page_size: int
    total_pages: int
