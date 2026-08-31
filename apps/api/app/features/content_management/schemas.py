from __future__ import annotations

from datetime import date, datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

from app.features.content_enrichment.schemas import ContentEnrichmentStatus
from app.features.comment_enrichment.schemas import CommentEnrichmentStepStatus
from app.features.shared.platforms import PlatformName

SkipReason = Literal[
    "COMMERCIAL",
    "LOW_INFORMATION",
    "SPAM_ENGAGEMENT",
    "PERSONAL_NON_PUBLIC",
    "OTHER",
]

CommentEnrichmentSummaryStatus = Literal["DISABLED", "NOT_CRAWLED", "PENDING", "PARTIAL", "DONE"]
TargetCommentsCrawlMode = Literal["ALL", "MIN_COMMENT_COUNT"]


class SocialContentManagementFilters(BaseModel):
    platform: PlatformName = "instagram"
    published_from: date | None = None
    published_to: date | None = None
    should_enrich: bool | None = None
    skip_reason: SkipReason | None = None
    primary_topic: str | None = Field(default=None, max_length=60)
    subtopic: str | None = Field(default=None, max_length=60)
    comment_crawl_enabled: bool | None = None
    main_entity: str | None = Field(default=None, max_length=180)
    location: str | None = Field(default=None, max_length=180)
    keyword: str | None = Field(default=None, max_length=200)
    author_username: str | None = Field(default=None, max_length=255)


class SocialContentManagementListItem(BaseModel):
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
    comment_count: int | None = None
    comment_crawl_enabled: bool = False
    comment_crawl_status: str | None = None
    comments_collected_count: int = 0
    stored_comment_count: int = 0
    analyzed_comment_count: int = 0
    comment_enrichment_status: CommentEnrichmentSummaryStatus = "DISABLED"
    target_comments_enabled: bool | None = None
    target_comments_crawl_mode: TargetCommentsCrawlMode | None = None
    target_comments_min_count: int | None = None
    last_comment_crawled_at: datetime | None = None
    next_comment_crawl_at: datetime | None = None
    comment_status_reason: str | None = None


class SocialContentManagementListResponse(BaseModel):
    items: list[SocialContentManagementListItem]
    page: int
    page_size: int
    total_items: int
    total_pages: int


class SocialContentManagementDetail(SocialContentManagementListItem):
    content_url: str
    content_type: str | None = None
    media_type: str | None = None
    media_url: str | None = None
    like_count: int | None = None
    comment_count: int | None = None
    share_count: int | None = None
    view_count: int | None = None
    repost_count: int | None = None
    model_provider: str | None = None
    model_name: str | None = None
    prompt_version: str | None = None
    raw_response: str | None = None
    error_message: str | None = None
    processed_at: datetime | None = None
    input_token_count: int | None = None
    output_token_count: int | None = None
    raw_data: dict[str, Any] | list[Any] | str | int | float | bool | None = None


class SocialContentCommentItem(BaseModel):
    id: int
    content_id: int
    username: str | None = None
    comment_text: str | None = None
    like_count: int | None = None
    reply_count: int | None = None
    commented_at: datetime | None = None
    sentiment: str | None = None
    sentiment_score: float | None = None
    sentiment_status: CommentEnrichmentStepStatus
    sentiment_error_message: str | None = None
    emotion: str | None = None
    emotion_score: float | None = None
    emotion_status: CommentEnrichmentStepStatus
    emotion_error_message: str | None = None
    embedding_status: CommentEnrichmentStepStatus
    embedding_error_message: str | None = None
    enrichment_version: str | None = None
    processed_at: datetime | None = None
    updated_at: datetime | None = None


class SocialContentCommentListResponse(BaseModel):
    items: list[SocialContentCommentItem]
    page: int
    page_size: int
    total_items: int
    total_pages: int


class SocialContentCommentDistributionItem(BaseModel):
    label: str
    count: int
    percentage: float


class SocialContentCommentWordCloudItem(BaseModel):
    word: str
    count: int


class SocialContentCommentAnalysisTopComment(BaseModel):
    id: int
    username: str | None = None
    comment_text: str | None = None
    like_count: int | None = None
    sentiment: str | None = None
    emotion: str | None = None


class SocialContentCommentAnalysisClusterPoint(BaseModel):
    comment_id: int
    username: str | None = None
    comment: str | None = None
    like_count: int | None = None
    sentiment: str | None = None
    emotion: str | None = None
    cluster_label: int
    x: float
    y: float


class SocialContentCommentRepresentativeComment(BaseModel):
    comment_id: int
    username: str | None = None
    comment: str | None = None
    like_count: int | None = None
    sentiment: str | None = None
    emotion: str | None = None
    similarity: float | None = None


class SocialContentCommentClusterGroup(BaseModel):
    cluster_label: int
    name: str
    comment_count: int
    percentage: float
    dominant_sentiment: str | None = None
    dominant_emotion: str | None = None
    sentiment_distribution: dict[str, int] = Field(default_factory=dict)
    emotion_distribution: dict[str, int] = Field(default_factory=dict)
    representative_comments: list[SocialContentCommentRepresentativeComment] = Field(default_factory=list)


class SocialContentCommentAnalysisClusterSummary(BaseModel):
    cluster_count: int = 0
    clustered_comments: int = 0
    noise_comments: int = 0
    unclustered_comments: int = 0
    unclustered_percentage: float = 0.0


class SocialContentCommentAnalysisResponse(BaseModel):
    total_comments: int
    analyzed_comments: int
    sentiment_distribution: list[SocialContentCommentDistributionItem]
    emotion_distribution: list[SocialContentCommentDistributionItem]
    dominant_emotion: str | None = None
    top_comments: list[SocialContentCommentAnalysisTopComment]
    clusters: list[SocialContentCommentAnalysisClusterPoint] = Field(default_factory=list)
    cluster_summary: SocialContentCommentAnalysisClusterSummary = Field(
        default_factory=SocialContentCommentAnalysisClusterSummary
    )
    cluster_groups: list[SocialContentCommentClusterGroup] = Field(default_factory=list)
    word_cloud: list[SocialContentCommentWordCloudItem] = Field(default_factory=list)
    comment_embeddings_available: bool = False
