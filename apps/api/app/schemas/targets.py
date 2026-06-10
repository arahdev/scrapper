from datetime import datetime
from uuid import UUID

from pydantic import BaseModel

from app.schemas.platforms import PlatformName


class InstagramTargetAccountCreateRequest(BaseModel):
    platform: PlatformName = "instagram"
    label: str
    username: str


class InstagramTargetAccountResponse(BaseModel):
    id: UUID
    platform: PlatformName = "instagram"
    label: str
    username: str
    target_url: str
    created_at: datetime
    updated_at: datetime


class InstagramTargetAccountListResponse(BaseModel):
    items: list[InstagramTargetAccountResponse]
