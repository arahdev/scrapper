from uuid import UUID

from datetime import datetime
from typing import Literal

from pydantic import BaseModel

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


class SocialTargetAccountCreateRequest(BaseModel):
    platform: PlatformName = "instagram"
    label: str
    username: str
    account_type: SocialTargetAccountType


class SocialTargetAccountUpdateRequest(BaseModel):
    label: str | None = None
    username: str | None = None
    is_active: bool | None = None
    comments_enabled: bool | None = None
    account_type: SocialTargetAccountType | None = None


class SocialTargetAccountResponse(BaseModel):
    id: int
    platform: PlatformName = "instagram"
    label: str
    username: str
    account_type: SocialTargetAccountType | None = None
    target_url: str
    is_active: bool = True
    comments_enabled: bool = True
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
