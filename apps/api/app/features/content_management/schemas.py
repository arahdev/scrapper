from __future__ import annotations

from datetime import date, datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

from app.features.content_enrichment.schemas import ContentEnrichmentStatus
from app.features.shared.platforms import PlatformName

SkipReason = Literal[
    "COMMERCIAL",
    "LOW_INFORMATION",
    "SPAM_ENGAGEMENT",
    "PERSONAL_NON_PUBLIC",
    "OTHER",
]


class SocialContentManagementFilters(BaseModel):
    platform: PlatformName = "instagram"
    published_from: date | None = None
    published_to: date | None = None
    should_enrich: bool | None = None
    skip_reason: SkipReason | None = None
    primary_topic: str | None = Field(default=None, max_length=60)
    subtopic: str | None = Field(default=None, max_length=60)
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
