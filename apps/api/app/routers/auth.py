from __future__ import annotations

from fastapi import APIRouter, Depends

from app.schemas.auth import (
    AuthBootstrapRequest,
    AuthLoginRequest,
    AuthLogoutRequest,
    AuthLogoutResponse,
    AuthRefreshRequest,
    AuthTokenResponse,
    AuthUserResponse,
)
from app.services.auth.dependencies import get_current_user
from app.services.auth.service import authenticate_user, bootstrap_admin, refresh_auth_session, revoke_refresh_token

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/bootstrap", response_model=AuthTokenResponse, status_code=201)
def bootstrap(payload: AuthBootstrapRequest) -> AuthTokenResponse:
    return bootstrap_admin(payload)


@router.post("/login", response_model=AuthTokenResponse)
def login(payload: AuthLoginRequest) -> AuthTokenResponse:
    return authenticate_user(payload)


@router.post("/refresh", response_model=AuthTokenResponse)
def refresh(payload: AuthRefreshRequest) -> AuthTokenResponse:
    return refresh_auth_session(payload)


@router.get("/me", response_model=AuthUserResponse)
def me(current_user: AuthUserResponse = Depends(get_current_user)) -> AuthUserResponse:
    return current_user


@router.post("/logout", response_model=AuthLogoutResponse)
def logout(payload: AuthLogoutRequest | None = None) -> AuthLogoutResponse:
    revoke_refresh_token(payload.refresh_token if payload else None)
    return AuthLogoutResponse(logged_out=True)
