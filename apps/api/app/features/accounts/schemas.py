from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel

from app.features.shared.platforms import PlatformName

AccountStatus = Literal[
    "SESSION_NOT_FOUND",
    "NEED_RELOGIN",
    "CHALLENGE_REQUIRED",
    "NETWORK_TIMEOUT",
    "UNKNOWN_ERROR",
    "VALID",
    "LOGIN_PENDING",
    "LOGIN_SESSION_SAVED",
    "CANCELLED",
    "LOGGED_OUT",
    "IDLE",
]


class SocialAccountCreateRequest(BaseModel):
    platform: PlatformName = "instagram"
    label: str
    username: str | None = None


class SocialAccountUpdateRequest(BaseModel):
    label: str | None = None
    username: str | None = None


class SocialAccountResponse(BaseModel):
    id: UUID
    platform: PlatformName = "instagram"
    account_key: str
    label: str
    username: str | None = None
    storage_state_path: str
    session_status: AccountStatus
    last_checked_at: datetime | None = None
    created_at: datetime
    updated_at: datetime


class SocialAccountListResponse(BaseModel):
    items: list[SocialAccountResponse]


class SocialAccountSelectRequest(BaseModel):
    account_id: UUID


class SocialAccountSessionImportRequest(BaseModel):
    sessionid: str | None = None
    cookie_header: str | None = None
    cookies: dict[str, str] | None = None
