from __future__ import annotations

from fastapi import APIRouter, Cookie, Depends, Request, Response

from app.config import settings
from app.features.auth.dependencies import get_current_user
from app.features.auth.schemas import (
    AuthBootstrapRequest,
    AuthLoginRequest,
    AuthLogoutRequest,
    AuthLogoutResponse,
    AuthRefreshRequest,
    AuthTokenResponse,
    AuthUserResponse,
)
from app.features.auth.security import refresh_cookie_max_age
from app.features.auth.service import (
    authenticate_user,
    bootstrap_admin,
    refresh_auth_session,
    revoke_refresh_token,
)
from app.features.shared.response import ApiSuccessResponse, STANDARD_ERROR_RESPONSES
from app.response import created_response, success_response

router = APIRouter(prefix="/auth", tags=["auth"], responses=STANDARD_ERROR_RESPONSES)


def _client_ip_from_request(request: Request) -> str | None:
    forwarded_for = request.headers.get("x-forwarded-for", "")
    if forwarded_for.strip():
        return forwarded_for.split(",")[0].strip()
    return request.client.host if request.client else None


def _set_refresh_cookie(response: Response, refresh_token: str) -> None:
    response.set_cookie(
        key=settings.auth_refresh_cookie_name,
        value=refresh_token,
        max_age=refresh_cookie_max_age(),
        httponly=True,
        secure=settings.auth_refresh_cookie_secure,
        samesite=settings.auth_refresh_cookie_samesite,
        path="/auth",
    )


def _clear_refresh_cookie(response: Response) -> None:
    response.delete_cookie(
        key=settings.auth_refresh_cookie_name,
        httponly=True,
        secure=settings.auth_refresh_cookie_secure,
        samesite=settings.auth_refresh_cookie_samesite,
        path="/auth",
    )


@router.post("/bootstrap", response_model=ApiSuccessResponse[AuthTokenResponse], status_code=201)
def bootstrap(payload: AuthBootstrapRequest) -> Response:
    auth_response = bootstrap_admin(payload)
    response = created_response(auth_response, message="Bootstrap admin berhasil.")
    _set_refresh_cookie(response, auth_response.refresh_token)
    return response


@router.post("/login", response_model=ApiSuccessResponse[AuthTokenResponse])
def login(payload: AuthLoginRequest, request: Request) -> Response:
    auth_response = authenticate_user(payload, client_ip=_client_ip_from_request(request))
    response = success_response(auth_response, message="Login berhasil.")
    _set_refresh_cookie(response, auth_response.refresh_token)
    return response


@router.post("/refresh", response_model=ApiSuccessResponse[AuthTokenResponse])
def refresh(
    payload: AuthRefreshRequest | None = None,
    refresh_token_cookie: str | None = Cookie(default=None, alias=settings.auth_refresh_cookie_name),
) -> Response:
    auth_response = refresh_auth_session(payload, refresh_token_from_cookie=refresh_token_cookie)
    response = success_response(auth_response, message="Token berhasil diperbarui.")
    _set_refresh_cookie(response, auth_response.refresh_token)
    return response


@router.get("/me", response_model=ApiSuccessResponse[AuthUserResponse])
def me(current_user: AuthUserResponse = Depends(get_current_user)) -> Response:
    return success_response(current_user, message="Profil user berhasil diambil.")


@router.post("/logout", response_model=ApiSuccessResponse[AuthLogoutResponse])
def logout(
    payload: AuthLogoutRequest | None = None,
    refresh_token_cookie: str | None = Cookie(default=None, alias=settings.auth_refresh_cookie_name),
) -> Response:
    revoke_refresh_token((payload.refresh_token if payload else None) or refresh_token_cookie)
    response = success_response(AuthLogoutResponse(logged_out=True), message="Logout berhasil.")
    _clear_refresh_cookie(response)
    return response
