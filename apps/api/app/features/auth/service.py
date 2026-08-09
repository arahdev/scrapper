from __future__ import annotations

from datetime import UTC, datetime
from dataclasses import dataclass
import json
import re
from urllib.parse import urlencode
from urllib.request import urlopen
from urllib.error import HTTPError, URLError
from uuid import UUID

from fastapi import HTTPException, status

from app.config import settings
from app.repositories import user_repository
from app.features.auth import repository as auth_repository
from app.features.auth.schemas import (
    AuthBootstrapRequest,
    AuthLoginRequest,
    AuthRefreshRequest,
    AuthTokenResponse,
    AuthUserResponse,
    GoogleLoginRequest,
)
from app.features.auth.security import (
    create_access_token,
    generate_refresh_token,
    hash_password,
    hash_refresh_token,
    refresh_token_expires_at,
    verify_password,
)
from app.features.auth.login_throttle import (
    ensure_login_allowed,
    record_login_failure,
    reset_login_failures,
)

EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


@dataclass(frozen=True)
class GoogleIdentity:
    sub: str
    email: str
    name: str | None
    picture_url: str | None


def normalize_email(email: str) -> str:
    normalized = email.strip().lower()
    if not EMAIL_PATTERN.match(normalized):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Email tidak valid.",
        )
    return normalized


def validate_password_strength(password: str) -> None:
    if len(password) < 12:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Password minimal 12 karakter.",
        )
    if not any(char.isalpha() for char in password) or not any(char.isdigit() for char in password):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Password harus berisi huruf dan angka.",
        )


def _issue_session(user: AuthUserResponse) -> tuple[AuthTokenResponse, UUID]:
    access_token, expires_at = create_access_token(
        subject=str(user.id),
        email=user.email,
        role=user.role,
    )
    refresh_token = generate_refresh_token()
    refresh_expires_at = refresh_token_expires_at()
    refresh_token_id = auth_repository.create_refresh_token(
        user_id=user.id,
        token_hash=hash_refresh_token(refresh_token),
        expires_at=refresh_expires_at,
    )
    return (
        AuthTokenResponse(
            access_token=access_token,
            refresh_token=refresh_token,
            expires_at=expires_at,
            refresh_expires_at=refresh_expires_at,
            user=user,
        ),
        refresh_token_id,
    )


def bootstrap_admin(payload: AuthBootstrapRequest) -> AuthTokenResponse:
    if user_repository.count_users() > 0:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Bootstrap sudah tidak tersedia karena user sudah ada.",
        )

    email = normalize_email(payload.email)
    validate_password_strength(payload.password)
    user = user_repository.create_user(
        email=email,
        password_hash=hash_password(payload.password),
        display_name=(payload.display_name or "").strip() or None,
        role="admin",
    )
    response, _ = _issue_session(user)
    return response


def _invalid_login_exception() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Email atau password salah.",
        headers={"WWW-Authenticate": "Bearer"},
    )


def authenticate_user(payload: AuthLoginRequest, *, client_ip: str | None = None) -> AuthTokenResponse:
    ensure_login_allowed(payload.email, client_ip)
    email = normalize_email(payload.email)
    user_record = user_repository.get_user_by_email(email)
    if not user_record:
        locked_until = record_login_failure(email, client_ip)
        if locked_until:
            from app.features.auth.login_throttle import _lockout_exception

            raise _lockout_exception(locked_until)
        raise _invalid_login_exception()

    user, password_hash = user_record
    if not user.is_active or not verify_password(payload.password, password_hash):
        locked_until = record_login_failure(email, client_ip)
        if locked_until:
            from app.features.auth.login_throttle import _lockout_exception

            raise _lockout_exception(locked_until)
        raise _invalid_login_exception()

    reset_login_failures(email, client_ip)
    user = user_repository.update_last_login_at(user.id) or user
    response, _ = _issue_session(user)
    return response


def authenticate_google_user(payload: GoogleLoginRequest) -> AuthTokenResponse:
    identity = verify_google_id_token(payload.credential)
    user = user_repository.upsert_google_user(
        google_sub=identity.sub,
        email=identity.email,
        display_name=identity.name,
        picture_url=identity.picture_url,
    )
    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="User tidak aktif.",
        )
    response, _ = _issue_session(user)
    return response


def verify_google_id_token(id_token: str) -> GoogleIdentity:
    client_id = settings.google_oauth_client_id.strip()
    if not client_id:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="GOOGLE_OAUTH_CLIENT_ID belum dikonfigurasi.",
        )

    tokeninfo_url = "https://oauth2.googleapis.com/tokeninfo?" + urlencode({"id_token": id_token})
    try:
        with urlopen(tokeninfo_url, timeout=settings.google_tokeninfo_timeout_seconds) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except HTTPError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Google credential tidak valid.",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc
    except (URLError, TimeoutError, json.JSONDecodeError) as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Verifikasi Google credential gagal.",
        ) from exc

    audience = str(payload.get("aud") or "")
    email_verified = payload.get("email_verified")
    if audience != client_id:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Audience Google credential tidak sesuai.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    if email_verified not in (True, "true", "True", "1", 1):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Email Google belum terverifikasi.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    google_sub = str(payload.get("sub") or "").strip()
    email = normalize_email(str(payload.get("email") or ""))
    if not google_sub:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Google credential tidak memiliki subject.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    return GoogleIdentity(
        sub=google_sub,
        email=email,
        name=str(payload.get("name") or "").strip() or None,
        picture_url=str(payload.get("picture") or "").strip() or None,
    )


def refresh_auth_session(
    payload: AuthRefreshRequest | None,
    *,
    refresh_token_from_cookie: str | None = None,
) -> AuthTokenResponse:
    refresh_token = (payload.refresh_token if payload else None) or refresh_token_from_cookie
    if not refresh_token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Refresh token tidak valid atau sudah kedaluwarsa.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    token_hash = hash_refresh_token(refresh_token)
    token_record = auth_repository.get_refresh_token(token_hash)
    if token_record is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Refresh token tidak valid atau sudah kedaluwarsa.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    if token_record["revoked_at"] is not None or token_record["expires_at"] <= datetime.now(UTC):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Refresh token tidak valid atau sudah kedaluwarsa.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    user = get_user_for_subject(str(token_record["user_id"]))
    response, replacement_token_id = _issue_session(user)
    auth_repository.replace_refresh_token(
        token_id=token_record["id"],
        replacement_token_id=replacement_token_id,
    )
    return response


def revoke_refresh_token(refresh_token: str | None) -> None:
    if not refresh_token:
        return
    auth_repository.revoke_refresh_token(hash_refresh_token(refresh_token))


def get_user_for_subject(subject: str) -> AuthUserResponse:
    try:
        user_id = UUID(subject)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token tidak valid.",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc

    user = user_repository.get_user_by_id(user_id)
    if user is None or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User tidak aktif atau tidak ditemukan.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return user
