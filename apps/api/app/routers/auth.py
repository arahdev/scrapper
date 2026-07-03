from __future__ import annotations

from fastapi import APIRouter, Depends

from app.schemas.auth import (
    AuthBootstrapRequest,
    AuthLoginRequest,
    AuthLogoutResponse,
    AuthTokenResponse,
    AuthUserResponse,
)
from app.services.auth.dependencies import get_current_user
from app.services.auth.service import authenticate_user, bootstrap_admin

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/bootstrap", response_model=AuthTokenResponse, status_code=201)
def bootstrap(payload: AuthBootstrapRequest) -> AuthTokenResponse:
    return bootstrap_admin(payload)


@router.post("/login", response_model=AuthTokenResponse)
def login(payload: AuthLoginRequest) -> AuthTokenResponse:
    return authenticate_user(payload)


@router.get("/me", response_model=AuthUserResponse)
def me(current_user: AuthUserResponse = Depends(get_current_user)) -> AuthUserResponse:
    return current_user


@router.post("/logout", response_model=AuthLogoutResponse)
def logout() -> AuthLogoutResponse:
    return AuthLogoutResponse(logged_out=True)
