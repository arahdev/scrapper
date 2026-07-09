from fastapi import APIRouter, HTTPException
from psycopg.errors import UniqueViolation

from app.response import created_response, success_response
from app.schemas.platforms import PlatformName
from app.schemas.response import ApiSuccessResponse, STANDARD_ERROR_RESPONSES
from app.schemas.targets import (
    SocialTargetAccountCreateRequest,
    SocialTargetAccountListResponse,
    SocialTargetAccountResponse,
)
from app.repositories.target_account_repository import (
    create_social_target_account,
    delete_social_target_account,
    list_social_target_accounts,
)

router = APIRouter(
    prefix="/social-target-accounts",
    tags=["social-target-accounts"],
    responses=STANDARD_ERROR_RESPONSES,
)


@router.get("", response_model=ApiSuccessResponse[SocialTargetAccountListResponse])
def list_target_accounts(platform: PlatformName = "instagram"):
    try:
        return success_response(
            SocialTargetAccountListResponse(items=list_social_target_accounts(platform)),
            message="Daftar target account berhasil diambil.",
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("", response_model=ApiSuccessResponse[SocialTargetAccountResponse], status_code=201)
def create_target_account(
    payload: SocialTargetAccountCreateRequest,
):
    try:
        return created_response(
            create_social_target_account(payload.label, payload.username, payload.platform),
            message="Target account berhasil dibuat.",
        )
    except UniqueViolation as exc:
        raise HTTPException(status_code=409, detail="Target account sudah terdaftar") from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.delete("/{target_account_id}", response_model=ApiSuccessResponse[dict[str, bool]])
def remove_target_account(
    target_account_id: int,
    platform: PlatformName = "instagram",
) -> object:
    try:
        deleted = delete_social_target_account(target_account_id, platform)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if not deleted:
        raise HTTPException(status_code=404, detail="Social target account not found")
    return success_response({"deleted": True}, message="Target account berhasil dihapus.")
