from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from psycopg.errors import UniqueViolation

from app.response import created_response, success_response
from app.schemas.auth import AuthUserResponse
from app.schemas.response import ApiSuccessResponse, STANDARD_ERROR_RESPONSES
from app.schemas.users import UserCreateRequest, UserListResponse, UserStatusUpdateRequest
from app.services.auth.admin_users import (
    create_managed_user,
    list_managed_users,
    update_user_status,
)
from app.services.auth.dependencies import require_admin_user

router = APIRouter(prefix="/users", tags=["users"], responses=STANDARD_ERROR_RESPONSES)


@router.get("", response_model=ApiSuccessResponse[UserListResponse], dependencies=[Depends(require_admin_user)])
def list_users():
    return success_response(
        UserListResponse(items=list_managed_users()),
        message="Daftar user berhasil diambil.",
    )


@router.post(
    "",
    response_model=ApiSuccessResponse[AuthUserResponse],
    status_code=201,
    dependencies=[Depends(require_admin_user)],
)
def create_user(payload: UserCreateRequest) -> AuthUserResponse:
    try:
        return created_response(
            create_managed_user(payload),
            message="User berhasil dibuat.",
        )
    except UniqueViolation as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Email user sudah terdaftar.",
        ) from exc


@router.patch("/{user_id}", response_model=ApiSuccessResponse[AuthUserResponse])
def patch_user_status(
    user_id: UUID,
    payload: UserStatusUpdateRequest,
    current_user: AuthUserResponse = Depends(require_admin_user),
):
    return success_response(
        update_user_status(user_id, payload, current_user),
        message="Status user berhasil diperbarui.",
    )
