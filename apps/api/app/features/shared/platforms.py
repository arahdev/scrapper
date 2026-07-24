from datetime import datetime

from pydantic import BaseModel

PlatformName = str


class SocialPlatformResponse(BaseModel):
    name: str
    display_name: str
    platform_code: str
    base_url: str
    worker_url: str
    is_active: bool
    created_at: datetime
    updated_at: datetime


class SocialPlatformListResponse(BaseModel):
    items: list[SocialPlatformResponse]
