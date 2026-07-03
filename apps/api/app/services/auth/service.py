from __future__ import annotations

import re
from uuid import UUID

from fastapi import HTTPException, status

from app.repositories import user_repository
from app.schemas.auth import AuthBootstrapRequest, AuthLoginRequest, AuthTokenResponse, AuthUserResponse
from app.services.auth.security import create_access_token, hash_password, verify_password

EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def _normalize_email(email: str) -> str:
    normalized = email.strip().lower()
    if not EMAIL_PATTERN.match(normalized):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Email tidak valid.",
        )
    return normalized


def _validate_password_strength(password: str) -> None:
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


def _token_response(user: AuthUserResponse) -> AuthTokenResponse:
    token, expires_at = create_access_token(
        subject=str(user.id),
        email=user.email,
        role=user.role,
    )
    return AuthTokenResponse(access_token=token, expires_at=expires_at, user=user)


def bootstrap_admin(payload: AuthBootstrapRequest) -> AuthTokenResponse:
    if user_repository.count_users() > 0:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Bootstrap sudah tidak tersedia karena user sudah ada.",
        )

    email = _normalize_email(payload.email)
    _validate_password_strength(payload.password)
    user = user_repository.create_user(
        email=email,
        password_hash=hash_password(payload.password),
        display_name=(payload.display_name or "").strip() or None,
        role="admin",
    )
    return _token_response(user)


def authenticate_user(payload: AuthLoginRequest) -> AuthTokenResponse:
    email = _normalize_email(payload.email)
    user_record = user_repository.get_user_by_email(email)
    if not user_record:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Email atau password salah.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    user, password_hash = user_record
    if not user.is_active or not verify_password(payload.password, password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Email atau password salah.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    user = user_repository.update_last_login_at(user.id) or user
    return _token_response(user)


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
