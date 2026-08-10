from __future__ import annotations

from datetime import date
from typing import Literal

from pydantic import BaseModel, Field


class AnalyticsFilters(BaseModel):
    date_from: date
    date_to: date
    platform: str | None = None
    topic: str | None = None
    entity: str | None = None
    location: str | None = None
    search: str | None = None


class AnalyticsKpi(BaseModel):
    key: str
    label: str
    value: int | float
    previous_value: int | float | None = None
    delta_percent: float | None = None
    delta_points: float | None = None


class AnalyticsPoint(BaseModel):
    date: date
    contents: int = 0
    relevant: int = 0
    comments: int = 0
    engagement: int = 0
    likes: int = 0
    views: int = 0
    shares: int = 0
    reposts: int = 0


class AnalyticsBreakdownItem(BaseModel):
    label: str
    value: int
    percent: float
    relevant: int = 0
    relevance_rate: float = 0
    comments: int = 0
    engagement: int = 0


class TopicTrendSeries(BaseModel):
    topic: str
    points: list[AnalyticsPoint]


class SourceAccountItem(BaseModel):
    account: str
    content: int
    relevant: int
    relevance_rate: float
    engagement: int


class EnrichmentCoverage(BaseModel):
    relevant: int
    skipped: int
    pending: int
    total: int
    coverage_rate: float


class AnalyticsOptions(BaseModel):
    platforms: list[str]
    topics: list[str]
    entities: list[str]
    locations: list[str]


class AnalyticsOverviewResponse(BaseModel):
    filters: AnalyticsFilters
    options: AnalyticsOptions
    kpis: list[AnalyticsKpi]
    content_volume: list[AnalyticsPoint]
    topic_distribution: list[AnalyticsBreakdownItem]
    topic_trend: list[TopicTrendSeries]
    top_entities: list[AnalyticsBreakdownItem]
    top_locations: list[AnalyticsBreakdownItem]
    top_sources: list[SourceAccountItem]
    enrichment_coverage: EnrichmentCoverage
    engagement_over_time: list[AnalyticsPoint]


class PublicLandingSummaryResponse(BaseModel):
    filters: AnalyticsFilters
    kpis: list[AnalyticsKpi]
    content_volume: list[AnalyticsPoint]
    topic_distribution: list[AnalyticsBreakdownItem]
    top_entities: list[AnalyticsBreakdownItem]
    enrichment_coverage: EnrichmentCoverage
    source_count: int
    topic_count: int


class AnalyticsBreakdownResponse(BaseModel):
    filters: AnalyticsFilters
    items: list[AnalyticsBreakdownItem]
    total: int = 0
    page: int = 1
    page_size: int = 20


class AnalyticsSourcesResponse(BaseModel):
    filters: AnalyticsFilters
    items: list[SourceAccountItem]
    total: int = 0
    page: int = 1
    page_size: int = 20


class AnalyticsEngagementResponse(BaseModel):
    filters: AnalyticsFilters
    items: list[AnalyticsPoint]


AnalyticsDimension = Literal["topics", "entities", "locations"]


class AnalyticsQuery(BaseModel):
    date_from: date | None = None
    date_to: date | None = None
    platform: str | None = Field(default=None, max_length=50)
    topic: str | None = Field(default=None, max_length=60)
    entity: str | None = Field(default=None, max_length=180)
    location: str | None = Field(default=None, max_length=180)
    search: str | None = Field(default=None, max_length=120)
