from __future__ import annotations

from fastapi import APIRouter, Cookie, Depends, HTTPException, Request, Response, status

from app.config import settings
from app.features.auth.dependencies import TwoFactorPrincipal, get_current_user, get_two_factor_principal
from app.features.auth.schemas import (
    AuthBootstrapRequest,
    AuthLoginResponse,
    AuthLoginRequest,
    AuthLogoutRequest,
    AuthLogoutResponse,
    AuthRefreshRequest,
    AuthTokenResponse,
    AuthTotpSetupResponse,
    AuthTotpVerifyRequest,
    AuthUserResponse,
    GoogleLoginRequest,
)
from app.features.auth.security import access_cookie_max_age, refresh_cookie_max_age
from app.features.auth.service import (
    authenticate_user,
    authenticate_google_user,
    bootstrap_admin,
    refresh_auth_session,
    revoke_refresh_token,
    start_totp_setup,
    verify_totp_login,
    verify_totp_setup,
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
        path="/",
    )


def _set_access_cookie(response: Response, access_token: str) -> None:
    response.set_cookie(
        key=settings.auth_access_cookie_name,
        value=access_token,
        max_age=access_cookie_max_age(),
        httponly=True,
        secure=settings.auth_access_cookie_secure,
        samesite=settings.auth_access_cookie_samesite,
        path="/",
    )


def _clear_refresh_cookie(response: Response) -> None:
    response.delete_cookie(
        key=settings.auth_refresh_cookie_name,
        httponly=True,
        secure=settings.auth_refresh_cookie_secure,
        samesite=settings.auth_refresh_cookie_samesite,
        path="/",
    )


def _clear_access_cookie(response: Response) -> None:
    response.delete_cookie(
        key=settings.auth_access_cookie_name,
        httponly=True,
        secure=settings.auth_access_cookie_secure,
        samesite=settings.auth_access_cookie_samesite,
        path="/",
    )


@router.post("/bootstrap", response_model=ApiSuccessResponse[AuthTokenResponse], status_code=201)
def bootstrap(payload: AuthBootstrapRequest) -> Response:
    auth_response = bootstrap_admin(payload)
    response = created_response(auth_response, message="Bootstrap admin berhasil.")
    _set_access_cookie(response, auth_response.access_token)
    _set_refresh_cookie(response, auth_response.refresh_token)
    return response


@router.post("/login", response_model=ApiSuccessResponse[AuthLoginResponse])
def login(payload: AuthLoginRequest, request: Request) -> Response:
    auth_response = authenticate_user(payload, client_ip=_client_ip_from_request(request))
    response = success_response(auth_response, message="Login berhasil.")
    if isinstance(auth_response, AuthTokenResponse):
        _set_access_cookie(response, auth_response.access_token)
        _set_refresh_cookie(response, auth_response.refresh_token)
    else:
        _clear_access_cookie(response)
        _clear_refresh_cookie(response)
    return response


def _ensure_two_factor_challenge(principal: TwoFactorPrincipal, expected_challenge: str) -> None:
    if principal.challenge != expected_challenge:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Challenge 2FA tidak sesuai.",
        )


@router.post("/totp/setup", response_model=ApiSuccessResponse[AuthTotpSetupResponse])
def totp_setup(principal: TwoFactorPrincipal = Depends(get_two_factor_principal)) -> Response:
    _ensure_two_factor_challenge(principal, "setup")
    return success_response(
        start_totp_setup(principal.user),
        message="Setup Authenticator berhasil dibuat.",
    )


@router.post("/totp/setup/verify", response_model=ApiSuccessResponse[AuthTokenResponse])
def totp_setup_verify(
    payload: AuthTotpVerifyRequest,
    request: Request,
    principal: TwoFactorPrincipal = Depends(get_two_factor_principal),
) -> Response:
    _ensure_two_factor_challenge(principal, "setup")
    auth_response = verify_totp_setup(
        principal.user,
        payload,
        client_ip=_client_ip_from_request(request),
    )
    response = success_response(auth_response, message="Authenticator berhasil diaktifkan.")
    _set_access_cookie(response, auth_response.access_token)
    _set_refresh_cookie(response, auth_response.refresh_token)
    return response


@router.post("/totp/verify", response_model=ApiSuccessResponse[AuthTokenResponse])
def totp_verify(
    payload: AuthTotpVerifyRequest,
    request: Request,
    principal: TwoFactorPrincipal = Depends(get_two_factor_principal),
) -> Response:
    _ensure_two_factor_challenge(principal, "verify")
    auth_response = verify_totp_login(
        principal.user,
        payload,
        client_ip=_client_ip_from_request(request),
    )
    response = success_response(auth_response, message="Verifikasi 2FA berhasil.")
    _set_access_cookie(response, auth_response.access_token)
    _set_refresh_cookie(response, auth_response.refresh_token)
    return response


@router.post("/google", response_model=ApiSuccessResponse[AuthTokenResponse])
def google_login(payload: GoogleLoginRequest) -> Response:
    auth_response = authenticate_google_user(payload)
    response = success_response(auth_response, message="Login Google berhasil.")
    _set_access_cookie(response, auth_response.access_token)
    _set_refresh_cookie(response, auth_response.refresh_token)
    return response


@router.post("/refresh", response_model=ApiSuccessResponse[AuthTokenResponse])
def refresh(
    payload: AuthRefreshRequest | None = None,
    refresh_token_cookie: str | None = Cookie(default=None, alias=settings.auth_refresh_cookie_name),
) -> Response:
    auth_response = refresh_auth_session(payload, refresh_token_from_cookie=refresh_token_cookie)
    response = success_response(auth_response, message="Token berhasil diperbarui.")
    _set_access_cookie(response, auth_response.access_token)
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
    _clear_access_cookie(response)
    _clear_refresh_cookie(response)
    return response
