from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel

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


class InstagramAccountCreateRequest(BaseModel):
    label: str
    username: str | None = None


class InstagramAccountUpdateRequest(BaseModel):
    label: str | None = None
    username: str | None = None


class InstagramAccountResponse(BaseModel):
    id: UUID
    account_key: str
    label: str
    username: str | None = None
    storage_state_path: str
    session_status: AccountStatus
    last_checked_at: datetime | None = None
    created_at: datetime
    updated_at: datetime


class InstagramAccountListResponse(BaseModel):
    items: list[InstagramAccountResponse]


class InstagramAccountSelectRequest(BaseModel):
    account_id: UUID
