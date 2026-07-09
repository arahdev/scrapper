from __future__ import annotations

from pydantic import BaseModel, Field

from app.features.auth.schemas import AuthUserResponse


class UserCreateRequest(BaseModel):
    email: str = Field(min_length=3, max_length=320)
    password: str = Field(min_length=12, max_length=256)
    display_name: str | None = Field(default=None, max_length=120)
    role: str = Field(default="admin", min_length=3, max_length=40)


class UserStatusUpdateRequest(BaseModel):
    is_active: bool


class UserListResponse(BaseModel):
    items: list[AuthUserResponse]
