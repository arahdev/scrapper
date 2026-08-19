from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from fastapi import Cookie, Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.config import settings
from app.features.auth.schemas import AuthUserResponse
from app.features.auth.security import AuthTokenError, decode_access_token
from app.features.auth.service import get_user_for_subject

bearer_scheme = HTTPBearer(auto_error=False)


@dataclass(frozen=True)
class TwoFactorPrincipal:
    user: AuthUserResponse
    challenge: Literal["setup", "verify"]


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    access_token_cookie: str | None = Cookie(default=None, alias=settings.auth_access_cookie_name),
) -> AuthUserResponse:
    token = access_token_cookie
    if credentials is not None and credentials.scheme.lower() == "bearer":
        token = credentials.credentials
    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token autentikasi wajib dikirim.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    try:
        payload = decode_access_token(token)
    except AuthTokenError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token tidak valid atau sudah kedaluwarsa.",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc

    if payload.get("auth_stage", "full") != "full":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Verifikasi 2FA wajib diselesaikan sebelum mengakses dashboard.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    current_user = get_user_for_subject(str(payload["sub"]))
    if (
        current_user.role.strip().lower() == "admin"
        and current_user.totp_enabled
        and payload.get("totp_verified") is not True
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Verifikasi 2FA wajib diselesaikan sebelum mengakses dashboard.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    return current_user


def get_two_factor_principal(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
) -> TwoFactorPrincipal:
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token 2FA wajib dikirim.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    try:
        payload = decode_access_token(credentials.credentials)
    except AuthTokenError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token 2FA tidak valid atau sudah kedaluwarsa.",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc

    if payload.get("auth_stage") != "totp_pending":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token 2FA tidak valid atau sudah kedaluwarsa.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    challenge = payload.get("totp_challenge")
    if challenge not in {"setup", "verify"}:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Challenge 2FA tidak valid.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    return TwoFactorPrincipal(
        user=get_user_for_subject(str(payload["sub"])),
        challenge=challenge,
    )


def require_admin_user(current_user: AuthUserResponse = Depends(get_current_user)) -> AuthUserResponse:
    if current_user.role.strip().lower() != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Hanya admin yang boleh mengakses fitur ini.",
        )
    return current_user
