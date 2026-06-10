from datetime import datetime
from uuid import UUID

from pydantic import BaseModel


class InstagramTargetAccountCreateRequest(BaseModel):
    label: str
    username: str


class InstagramTargetAccountResponse(BaseModel):
    id: UUID
    label: str
    username: str
    target_url: str
    created_at: datetime
    updated_at: datetime


class InstagramTargetAccountListResponse(BaseModel):
    items: list[InstagramTargetAccountResponse]
