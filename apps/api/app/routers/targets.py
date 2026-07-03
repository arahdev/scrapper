from uuid import UUID

from fastapi import APIRouter, HTTPException
from psycopg.errors import UniqueViolation

from app.schemas.platforms import PlatformName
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

router = APIRouter(prefix="/social-target-accounts", tags=["social-target-accounts"])


@router.get("", response_model=SocialTargetAccountListResponse)
def list_target_accounts(platform: PlatformName = "instagram") -> SocialTargetAccountListResponse:
    try:
        return SocialTargetAccountListResponse(items=list_social_target_accounts(platform))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("", response_model=SocialTargetAccountResponse)
def create_target_account(
    payload: SocialTargetAccountCreateRequest,
) -> SocialTargetAccountResponse:
    try:
        return create_social_target_account(payload.label, payload.username, payload.platform)
    except UniqueViolation as exc:
        raise HTTPException(status_code=409, detail="Target account sudah terdaftar") from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.delete("/{target_account_id}")
def remove_target_account(
    target_account_id: UUID,
    platform: PlatformName = "instagram",
) -> dict[str, bool]:
    try:
        deleted = delete_social_target_account(target_account_id, platform)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if not deleted:
        raise HTTPException(status_code=404, detail="Social target account not found")
    return {"deleted": True}
