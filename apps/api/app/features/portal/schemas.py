from __future__ import annotations

from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, Field

from app.features.analytics.schemas import (
    AnalyticsBreakdownItem,
    AnalyticsFilters,
    AnalyticsKpi,
    AnalyticsOptions,
    AnalyticsPoint,
    EnrichmentCoverage,
    SourceAccountItem,
    TopicMetricItem,
    TopicTrendSeries,
)
from app.features.comment_enrichment.schemas import CommentEnrichmentSummary
from app.features.content_management.schemas import SocialContentCommentAnalysisResponse
from app.features.content_enrichment.schemas import ContentEnrichmentStatus
from app.features.geo_intelligence.schemas import GeoIntelligenceFilters, GeoRegionLevel
from app.features.shared.platforms import PlatformName


PortalMetricStatus = Literal["available", "unavailable"]
IssueGrowthLevel = Literal["RAPID", "RISING", "STABLE", "DECLINING"]
IssueSort = Literal["recommended", "fastest_growth", "most_discussed", "most_engaged", "newest"]
IssueLifecycleFilter = Literal["ACTIVE", "COOLING_DOWN", "CLOSED"]


class PortalQuery(BaseModel):
    date_from: date | None = None
    date_to: date | None = None
    issue_id: int | None = Field(default=None, ge=1)
    platform: str | None = Field(default=None, max_length=50)
    topic: str | None = Field(default=None, max_length=60)
    entity: str | None = Field(default=None, max_length=180)
    location: str | None = Field(default=None, max_length=180)
    search: str | None = Field(default=None, max_length=120)


class PortalUnavailableMetric(BaseModel):
    available: bool = False
    status: PortalMetricStatus = "unavailable"
    reason: str | None = None


class PortalGrowthMetric(PortalUnavailableMetric):
    issue_id: int | None = None
    region_code: str | None = None
    region_name: str | None = None
    parent_code: str | None = None
    current_value: int | float | None = None
    previous_value: int | float | None = None
    absolute_growth: int | float | None = None
    growth_percent: float | None = None
    velocity: float | None = None
    velocity_1h: float | None = None
    velocity_6h: float | None = None
    velocity_24h: float | None = None
    warning_signal: str | None = None
    current_period_start: datetime | None = None
    current_period_end: datetime | None = None
    previous_period_start: datetime | None = None
    previous_period_end: datetime | None = None


class PortalCountMetric(PortalUnavailableMetric):
    value: int = 0


class PortalIssueListItem(BaseModel):
    id: int
    issue_name: str
    issue_scope: str
    primary_topic: str
    subtopic: str | None = None
    status: str
    content_count: int
    first_seen_at: datetime
    last_seen_at: datetime
    event_type: str | None = None
    main_entity: str | None = None
    related_entities: list[str] = Field(default_factory=list)
    location: str | None = None
    primary_location: str | None = None
    locations: list[str] = Field(default_factory=list)
    event_date: date | None = None
    event_start_date: date | None = None
    event_end_date: date | None = None
    canonical_event_summary: str | None = None
    member_count: int = 0
    merged_into_issue_id: int | None = None
    growth_level: IssueGrowthLevel = "STABLE"
    growth_rate: float = 0.0
    absolute_growth: int = 0
    current_window_count: int = 0
    previous_window_count: int = 0
    priority_score: float = 0.0
    metrics_calculated_at: datetime | None = None
    warning_signal: str | None = None
    growth: PortalGrowthMetric | None = None


class PortalIssueListResponse(BaseModel):
    items: list[PortalIssueListItem]
    page: int = 1
    page_size: int = 100
    total_items: int = 0
    total_pages: int = 0


class PortalIssueContentItem(BaseModel):
    content_id: int
    author_username: str | None = None
    caption: str | None = None
    published_at: datetime | None = None
    content_url: str
    content_type: str | None = None
    media_type: str | None = None
    media_url: str | None = None
    issue_assignment_status: str
    assigned_at: datetime | None = None
    primary_topic: str | None = None
    subtopic: str | None = None
    main_entity: str | None = None
    main_event: str | None = None
    location: str | None = None
    event_date: date | None = None


class PortalIssueContentsResponse(BaseModel):
    issue_id: int
    items: list[PortalIssueContentItem]
    total_items: int


class PortalRepresentativeComment(BaseModel):
    comment_id: int | None = None
    content_id: int | None = None
    username: str | None = None
    text: str | None = None
    like_count: int | None = None
    commented_at: datetime | None = None
    sentiment: str | None = None
    emotion: str | None = None


class PortalIssueSentimentTrendPoint(BaseModel):
    date: date
    positive: int = 0
    negative: int = 0
    neutral: int = 0
    positive_percentage: float = 0.0
    negative_percentage: float = 0.0
    neutral_percentage: float = 0.0


class PortalIssueConversationResponse(PortalUnavailableMetric):
    issue_id: int
    total_comments: int = 0
    analyzed_comment_count: int = 0
    analyzed_content_count: int = 0
    negative_sentiment_percentage: float = 0.0
    dominant_emotion: str | None = None
    sentiment_distribution: dict[str, int] = Field(default_factory=dict)
    emotion_distribution: dict[str, int] = Field(default_factory=dict)
    sentiment_trend: list[PortalIssueSentimentTrendPoint] = Field(default_factory=list)
    representative_comments: list[PortalRepresentativeComment] = Field(default_factory=list)


class PortalIssueCommentsResponse(PortalUnavailableMetric):
    issue_id: int
    page: int = 1
    page_size: int = 20
    total_items: int = 0
    total_pages: int = 0
    items: list[PortalRepresentativeComment] = Field(default_factory=list)


class PortalIssueGeographicLocation(BaseModel):
    name: str
    latitude: float
    longitude: float
    content_count: int = 0
    content_ids: list[int] = Field(default_factory=list)
    content_percentage: float = 0.0
    analyzed_comments: int = 0
    negative_sentiment_percentage: float = 0.0
    dominant_sentiment: str | None = None
    dominant_emotion: str | None = None


class PortalIssueGeographicResponse(PortalUnavailableMetric):
    issue_id: int
    primary_location: str | None = None
    geolocated_contents: int = 0
    total_issue_contents: int = 0
    locations: list[PortalIssueGeographicLocation] = Field(default_factory=list)


class PortalContentCommentAnalysisResponse(SocialContentCommentAnalysisResponse):
    pass


class PortalIssueDetailResponse(PortalIssueListItem):
    contents: list[PortalIssueContentItem]
    analyzed_comment_count: PortalCountMetric
    conversation: PortalIssueConversationResponse


class PortalContentItem(BaseModel):
    id: int
    platform: PlatformName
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
    enrichment_status: ContentEnrichmentStatus
    issue_id: int | None = None
    issue_name: str | None = None
    issue_scope: str | None = None
    issue_status: str | None = None
    issue_assignment_status: str | None = None


class PortalContentListResponse(BaseModel):
    items: list[PortalContentItem]
    page: int
    page_size: int
    total_items: int
    total_pages: int


class PortalContentDetail(PortalContentItem):
    content_url: str
    content_type: str | None = None
    media_type: str | None = None
    media_url: str | None = None
    like_count: int | None = None
    comment_count: int | None = None
    share_count: int | None = None
    view_count: int | None = None
    repost_count: int | None = None
    engagement_score: int | None = None
    audience_reaction_available: bool = False
    processed_at: datetime | None = None


class PortalContentCommentResponse(PortalUnavailableMetric):
    content_id: int
    total_comments: int = 0
    analyzed_comment_count: int = 0
    page: int = 1
    page_size: int = 20
    total_items: int = 0
    total_pages: int = 0
    items: list[PortalRepresentativeComment] = Field(default_factory=list)
    sentiment_distribution: dict[str, int] = Field(default_factory=dict)
    emotion_distribution: dict[str, int] = Field(default_factory=dict)


class PortalHighEngagementContentsResponse(BaseModel):
    items: list[PortalContentDetail]
    available: bool
    reason: str | None = None


class PortalGeoRegionItem(BaseModel):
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
    growth: PortalGrowthMetric | None = None
    top_issue: PortalIssueListItem | None = None


class PortalGeoSummary(BaseModel):
    filters: GeoIntelligenceFilters
    total_geocoded_content: int = 0
    matched: int = 0
    partial_match: int = 0
    ambiguous: int = 0
    region_count: int = 0
    issue_count: int = 0
    top_province: PortalGeoRegionItem | None = None
    top_regency: PortalGeoRegionItem | None = None
    fastest_growing_region: PortalGrowthMetric


class PortalGeoRegionsResponse(BaseModel):
    filters: GeoIntelligenceFilters
    level: GeoRegionLevel
    items: list[PortalGeoRegionItem]


class PortalGeoRegionDetailResponse(PortalGeoRegionItem):
    level: GeoRegionLevel


class PortalGeoRegionIssuesResponse(BaseModel):
    level: GeoRegionLevel
    region_code: str
    items: list[PortalIssueListItem]
    total_items: int
    page: int = 1
    page_size: int = 20
    total_pages: int = 0


class PortalGeoGrowthResponse(BaseModel):
    available: bool = False
    items: list[PortalGrowthMetric] = Field(default_factory=list)
    reason: str | None = None


class PortalTopicListResponse(BaseModel):
    filters: AnalyticsFilters
    items: list[TopicMetricItem]
    available: bool = True
    reason: str | None = None


class PortalTopicDetailResponse(BaseModel):
    filters: AnalyticsFilters
    topic: str
    count: int = 0
    previous_count: int = 0
    growth_rate: float | None = None
    subtopics: list[TopicMetricItem] = Field(default_factory=list)
    issues: list[PortalIssueListItem] = Field(default_factory=list)
    available: bool = True
    reason: str | None = None


class PortalOverviewResponse(BaseModel):
    filters: AnalyticsFilters
    options: AnalyticsOptions
    kpis: list[AnalyticsKpi]
    content_volume: list[AnalyticsPoint]
    topic_distribution: list[AnalyticsBreakdownItem]
    topic_trend: list[TopicTrendSeries]
    top_entities: list[AnalyticsBreakdownItem]
    top_locations: list[AnalyticsBreakdownItem]
    top_sources: list[SourceAccountItem]
    top_topics: list[TopicMetricItem] = Field(default_factory=list)
    enrichment_coverage: EnrichmentCoverage
    engagement_over_time: list[AnalyticsPoint]
    issues: list[PortalIssueListItem]
    emerging_issues: list[PortalIssueListItem]
    top_issues: list[PortalIssueListItem]
    trending_issues: list[PortalIssueListItem] = Field(default_factory=list)
    high_engagement_contents: PortalHighEngagementContentsResponse
    most_discussed_contents: PortalHighEngagementContentsResponse
    comment_coverage: CommentEnrichmentSummary
    geo_summary: PortalGeoSummary
    geo_regions: list[PortalGeoRegionItem]
    unavailable_metrics: list[PortalUnavailableMetric] = Field(default_factory=list)
