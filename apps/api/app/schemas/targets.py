from datetime import datetime
from uuid import UUID

from pydantic import BaseModel

from app.schemas.platforms import PlatformName


class SocialTargetAccountCreateRequest(BaseModel):
    platform: PlatformName = "instagram"
    label: str
    username: str


class SocialTargetAccountResponse(BaseModel):
    id: UUID
    platform: PlatformName = "instagram"
    label: str
    username: str
    target_url: str
    created_at: datetime
    updated_at: datetime


class SocialTargetAccountListResponse(BaseModel):
    items: list[SocialTargetAccountResponse]
