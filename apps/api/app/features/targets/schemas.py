from uuid import UUID

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from app.features.shared.platforms import PlatformName

SocialTargetAccountType = Literal[
    "MEDIA",
    "GOVERNMENT",
    "POLITICIAN",
    "PUBLIC_FIGURE",
    "BRAND",
    "COMPANY",
    "ORGANIZATION",
    "COMMUNITY",
    "ACADEMIC",
    "INFLUENCER",
    "NGO",
]
SocialTargetAccountCommentsCrawlMode = Literal["ALL", "MIN_COMMENT_COUNT"]
SocialTargetAccountGeoContext = dict[str, str]


class SocialTargetAccountCreateRequest(BaseModel):
    platform: PlatformName = "instagram"
    label: str
    username: str
    account_type: SocialTargetAccountType
    geo_context: SocialTargetAccountGeoContext | None = None
    comments_enabled: bool = True
    comments_crawl_mode: SocialTargetAccountCommentsCrawlMode = "MIN_COMMENT_COUNT"
    comments_min_count: int | None = Field(default=500, ge=0)


class SocialTargetAccountUpdateRequest(BaseModel):
    label: str | None = None
    username: str | None = None
    is_active: bool | None = None
    comments_enabled: bool | None = None
    comments_crawl_mode: SocialTargetAccountCommentsCrawlMode | None = None
    comments_min_count: int | None = Field(default=None, ge=0)
    account_type: SocialTargetAccountType | None = None
    geo_context: SocialTargetAccountGeoContext | None = None


class SocialTargetAccountResponse(BaseModel):
    id: int
    platform: PlatformName = "instagram"
    label: str
    username: str
    account_type: SocialTargetAccountType | None = None
    geo_context: SocialTargetAccountGeoContext | None = None
    target_url: str
    is_active: bool = True
    comments_enabled: bool = True
    comments_crawl_mode: SocialTargetAccountCommentsCrawlMode = "ALL"
    comments_min_count: int | None = None
    last_crawled_at: datetime | None = None
    profile_picture_url: str | None = None
    post_count: int | None = None
    follower_count: int | None = None
    following_count: int | None = None
    profile_description: str | None = None
    created_at: datetime
    updated_at: datetime


class SocialTargetAccountListResponse(BaseModel):
    items: list[SocialTargetAccountResponse]


class SocialTargetAccountProfileSyncRequest(BaseModel):
    account_id: UUID
    extraction_config_id: UUID
    target_account_ids: list[int]
    platform: PlatformName = "instagram"


class SocialTargetAccountProfileSyncItemResponse(BaseModel):
    target_account_id: int
    username: str
    status: Literal["succeeded", "failed"]
    message: str | None = None
    target: SocialTargetAccountResponse | None = None


class SocialTargetAccountProfileSyncResponse(BaseModel):
    items: list[SocialTargetAccountProfileSyncItemResponse]
    synced_count: int
    failed_count: int
