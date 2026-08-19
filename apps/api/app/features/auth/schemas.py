from __future__ import annotations

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field


class AuthLoginRequest(BaseModel):
    email: str = Field(min_length=3, max_length=320)
    password: str = Field(min_length=1, max_length=256)


class GoogleLoginRequest(BaseModel):
    credential: str = Field(min_length=20, max_length=4096)


class AuthBootstrapRequest(BaseModel):
    email: str = Field(min_length=3, max_length=320)
    password: str = Field(min_length=12, max_length=256)
    display_name: str | None = Field(default=None, max_length=120)


class AuthUserResponse(BaseModel):
    id: UUID
    google_sub: str | None = None
    email: str
    name: str | None = None
    display_name: str | None
    picture_url: str | None = None
    role: str
    status: str = "ACTIVE"
    is_active: bool
    totp_enabled: bool = False
    totp_verified_at: datetime | None = None
    last_login_at: datetime | None
    created_at: datetime
    updated_at: datetime


class AuthRefreshRequest(BaseModel):
    refresh_token: str | None = Field(default=None, min_length=16, max_length=512)


class AuthTokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_at: datetime
    refresh_expires_at: datetime
    user: AuthUserResponse


class AuthTwoFactorRequiredResponse(BaseModel):
    two_factor_required: Literal[True] = True
    challenge: Literal["setup", "verify"]
    two_factor_token: str
    expires_at: datetime
    user: AuthUserResponse


AuthLoginResponse = AuthTokenResponse | AuthTwoFactorRequiredResponse


class AuthTotpSetupResponse(BaseModel):
    provisioning_uri: str
    manual_setup_key: str
    issuer: str
    account_name: str


class AuthTotpVerifyRequest(BaseModel):
    code: str = Field(min_length=1, max_length=16)


class AuthLogoutRequest(BaseModel):
    refresh_token: str | None = Field(default=None, min_length=16, max_length=512)


class AuthLogoutResponse(BaseModel):
    logged_out: bool
