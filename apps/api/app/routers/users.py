from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from psycopg.errors import UniqueViolation

from app.schemas.auth import AuthUserResponse
from app.schemas.users import UserCreateRequest, UserListResponse, UserStatusUpdateRequest
from app.services.auth.admin_users import (
    create_managed_user,
    list_managed_users,
    update_user_status,
)
from app.services.auth.dependencies import require_admin_user

router = APIRouter(prefix="/users", tags=["users"])


@router.get("", response_model=UserListResponse, dependencies=[Depends(require_admin_user)])
def list_users() -> UserListResponse:
    return UserListResponse(items=list_managed_users())


@router.post(
    "",
    response_model=AuthUserResponse,
    status_code=201,
    dependencies=[Depends(require_admin_user)],
)
def create_user(payload: UserCreateRequest) -> AuthUserResponse:
    try:
        return create_managed_user(payload)
    except UniqueViolation as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Email user sudah terdaftar.",
        ) from exc


@router.patch("/{user_id}", response_model=AuthUserResponse)
def patch_user_status(
    user_id: UUID,
    payload: UserStatusUpdateRequest,
    current_user: AuthUserResponse = Depends(require_admin_user),
) -> AuthUserResponse:
    return update_user_status(user_id, payload, current_user)
