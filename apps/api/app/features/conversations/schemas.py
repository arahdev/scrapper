from __future__ import annotations

from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, Field

from app.features.analytics.schemas import AnalyticsFilters
from app.features.shared.platforms import PlatformName


ConversationSort = Literal["most_discussed", "most_negative", "most_positive", "most_polarized", "recent"]
PolarizationLevel = Literal["LOW", "MEDIUM", "HIGH"]


class ConversationDistributionItem(BaseModel):
    label: str
    count: int
    percentage: float


class ConversationSentimentTrendPoint(BaseModel):
    date: date
    positive: int = 0
    negative: int = 0
    neutral: int = 0
    positive_percentage: float = 0.0
    negative_percentage: float = 0.0
    neutral_percentage: float = 0.0


class ConversationSummary(BaseModel):
    comments_analyzed: int = 0
    contents_analyzed: int = 0
    negative_sentiment_percentage: float = 0.0
    dominant_emotion: str | None = None


class ConversationUnavailableMetric(BaseModel):
    available: bool = False
    reason: str | None = None


class FastestSentimentShift(ConversationUnavailableMetric):
    content_id: int | None = None
    platform: PlatformName | None = None
    source: str | None = None
    text_preview: str | None = None
    previous_negative_percentage: float | None = None
    current_negative_percentage: float | None = None
    delta_points: float | None = None


class ConversationListItem(BaseModel):
    content_id: int
    source: str | None = None
    platform: PlatformName
    published_at: datetime | None = None
    text_preview: str | None = None
    content_url: str | None = None
    analyzed_comments: int
    sentiment: dict[str, int] = Field(default_factory=dict)
    sentiment_percentages: dict[str, float] = Field(default_factory=dict)
    dominant_emotion: str | None = None
    cluster_count: int | None = None
    polarization_score: float
    polarization_level: PolarizationLevel | None = None


class ConversationHighlights(BaseModel):
    most_discussed: ConversationListItem | None = None
    most_negative: ConversationListItem | None = None
    most_positive: ConversationListItem | None = None
    most_polarized: ConversationListItem | None = None
    fastest_sentiment_shift: FastestSentimentShift


class ConversationListResponse(BaseModel):
    filters: AnalyticsFilters
    summary: ConversationSummary
    highlights: ConversationHighlights
    sentiment_distribution: list[ConversationDistributionItem]
    emotion_distribution: list[ConversationDistributionItem]
    sentiment_trend: list[ConversationSentimentTrendPoint] = Field(default_factory=list)
    items: list[ConversationListItem]
    page: int
    page_size: int
    total_items: int
    total_pages: int
