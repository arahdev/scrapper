from __future__ import annotations

from uuid import UUID

from fastapi import HTTPException, status

from app.features.auth.schemas import AuthUserResponse
from app.features.auth.security import hash_password
from app.features.auth.service import normalize_email, validate_password_strength
from app.features.users import repository as user_repository
from app.features.users.schemas import UserCreateRequest, UserStatusUpdateRequest


def list_managed_users() -> list[AuthUserResponse]:
    return user_repository.list_users()


def create_managed_user(payload: UserCreateRequest) -> AuthUserResponse:
    role = payload.role.strip().lower()
    if role != "admin":
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Role user saat ini hanya mendukung admin.",
        )

    email = normalize_email(payload.email)
    validate_password_strength(payload.password)
    return user_repository.create_user(
        email=email,
        password_hash=hash_password(payload.password),
        display_name=(payload.display_name or "").strip() or None,
        role=role,
    )


def update_user_status(
    user_id: UUID,
    payload: UserStatusUpdateRequest,
    current_user: AuthUserResponse,
) -> AuthUserResponse:
    user = user_repository.get_user_by_id(user_id)
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User tidak ditemukan.")

    if user.role == "admin" and not payload.is_active and user.is_active:
        active_admin_count = user_repository.count_active_users_by_role("admin")
        if active_admin_count <= 1:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Admin aktif terakhir tidak bisa dinonaktifkan.",
            )
        if current_user.id == user.id:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Tidak bisa menonaktifkan akun yang sedang dipakai login.",
            )

    updated = user_repository.set_user_active(user_id, payload.is_active)
    if updated is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User tidak ditemukan.")
    return updated
