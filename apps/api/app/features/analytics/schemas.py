from __future__ import annotations

from datetime import date, datetime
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
    date: datetime | date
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


class TopicMetricItem(BaseModel):
    name: str
    count: int
    previous_count: int = 0
    growth_rate: float | None = None


class TopicListResponse(BaseModel):
    filters: AnalyticsFilters
    items: list[TopicMetricItem]
    available: bool = True
    reason: str | None = None


class TopicDetailResponse(BaseModel):
    filters: AnalyticsFilters
    topic: str
    count: int = 0
    previous_count: int = 0
    growth_rate: float | None = None
    subtopics: list[TopicMetricItem] = Field(default_factory=list)
    available: bool = True
    reason: str | None = None


class TopicTrendSeries(BaseModel):
    topic: str
    points: list[AnalyticsPoint]


class SourceAccountItem(BaseModel):
    account: str
    platform: str | None = None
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
TimeSeriesGranularity = Literal["day", "hour"]


class AnalyticsQuery(BaseModel):
    date_from: date | None = None
    date_to: date | None = None
    platform: str | None = Field(default=None, max_length=50)
    topic: str | None = Field(default=None, max_length=60)
    entity: str | None = Field(default=None, max_length=180)
    location: str | None = Field(default=None, max_length=180)
    search: str | None = Field(default=None, max_length=120)


AnalyticsMetricStatus = Literal["available", "unavailable"]


class AnalyticsMetricAvailability(BaseModel):
    available: bool = False
    status: AnalyticsMetricStatus = "unavailable"
    reason: str | None = None


class IssueGrowthMetric(AnalyticsMetricAvailability):
    issue_id: int
    current_value: int = 0
    previous_value: int = 0
    absolute_growth: int = 0
    growth_percent: float | None = None
    velocity: float = 0
    velocity_1h: float = 0
    velocity_6h: float = 0
    velocity_24h: float = 0
    warning_signal: str | None = None
    current_period_start: datetime | None = None
    current_period_end: datetime | None = None
    previous_period_start: datetime | None = None
    previous_period_end: datetime | None = None


class RepresentativeComment(BaseModel):
    comment_id: int | None = None
    content_id: int | None = None
    username: str | None = None
    text: str | None = None
    like_count: int | None = None
    commented_at: datetime | None = None
    sentiment: str | None = None
    emotion: str | None = None


class CommentSentimentTrendPoint(BaseModel):
    date: date
    positive: int = 0
    negative: int = 0
    neutral: int = 0
    positive_percentage: float = 0.0
    negative_percentage: float = 0.0
    neutral_percentage: float = 0.0


class CommentAnalyticsSummary(AnalyticsMetricAvailability):
    issue_id: int | None = None
    content_id: int | None = None
    total_comments: int = 0
    analyzed_comment_count: int = 0
    analyzed_content_count: int = 0
    negative_sentiment_percentage: float = 0.0
    dominant_emotion: str | None = None
    sentiment_distribution: dict[str, int] = Field(default_factory=dict)
    emotion_distribution: dict[str, int] = Field(default_factory=dict)
    sentiment_trend: list[CommentSentimentTrendPoint] = Field(default_factory=list)
    representative_comments: list[RepresentativeComment] = Field(default_factory=list)


class EngagementContentItem(BaseModel):
    id: int
    platform: str
    author_username: str | None = None
    caption: str | None = None
    published_at: datetime | None = None
    should_enrich: bool | None = None
    skip_reason: str | None = None
    primary_topic: str | None = None
    subtopic: str | None = None
    main_entity: str | None = None
    main_event: str | None = None
    location: str | None = None
    event_date: date | None = None
    enrichment_status: str = "PENDING"
    issue_id: int | None = None
    issue_name: str | None = None
    issue_scope: str | None = None
    issue_status: str | None = None
    issue_assignment_status: str | None = None
    content_url: str = ""
    content_type: str | None = None
    media_type: str | None = None
    media_url: str | None = None
    like_count: int | None = None
    comment_count: int | None = None
    share_count: int | None = None
    view_count: int | None = None
    repost_count: int | None = None
    engagement_score: int = 0
    audience_reaction_available: bool = False


class HighEngagementContents(AnalyticsMetricAvailability):
    items: list[EngagementContentItem] = Field(default_factory=list)


TopContentSort = Literal["engagement", "comments"]


class TopContentResponse(AnalyticsMetricAvailability):
    items: list[EngagementContentItem] = Field(default_factory=list)


class GeoAnalyticsFilters(BaseModel):
    start_date: date | None = None
    end_date: date | None = None
    platform: str | None = None
    primary_topic: str | None = None
    subtopic: str | None = None
    issue_id: int | None = None


class GeoGrowthMetric(AnalyticsMetricAvailability):
    region_code: str
    region_name: str | None = None
    parent_code: str | None = None
    current_value: int = 0
    previous_value: int = 0
    absolute_growth: int = 0
    growth_percent: float | None = None
    velocity: float = 0
    warning_signal: str | None = None
    current_period_start: datetime | None = None
    current_period_end: datetime | None = None
    previous_period_start: datetime | None = None
    previous_period_end: datetime | None = None
