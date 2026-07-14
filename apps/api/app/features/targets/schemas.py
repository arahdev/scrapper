from datetime import datetime

from pydantic import BaseModel

from app.features.shared.platforms import PlatformName


class SocialTargetAccountCreateRequest(BaseModel):
    platform: PlatformName = "instagram"
    label: str
    username: str


class SocialTargetAccountUpdateRequest(BaseModel):
    comments_enabled: bool


class SocialTargetAccountResponse(BaseModel):
    id: int
    platform: PlatformName = "instagram"
    label: str
    username: str
    target_url: str
    is_active: bool = True
    comments_enabled: bool = True
    last_crawled_at: datetime | None = None
    created_at: datetime
    updated_at: datetime


class SocialTargetAccountListResponse(BaseModel):
    items: list[SocialTargetAccountResponse]
