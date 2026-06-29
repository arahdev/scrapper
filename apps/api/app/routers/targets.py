from uuid import UUID

from fastapi import APIRouter, HTTPException
from psycopg.errors import UniqueViolation

from app.schemas.platforms import PlatformName
from app.schemas.targets import (
    InstagramTargetAccountCreateRequest,
    InstagramTargetAccountListResponse,
    InstagramTargetAccountResponse,
)
from app.services.target_account_store import (
    create_instagram_target_account,
    delete_instagram_target_account,
    list_instagram_target_accounts,
)

router = APIRouter(prefix="/instagram-target-accounts", tags=["instagram-target-accounts"])


@router.get("", response_model=InstagramTargetAccountListResponse)
def list_target_accounts(platform: PlatformName = "instagram") -> InstagramTargetAccountListResponse:
    return InstagramTargetAccountListResponse(items=list_instagram_target_accounts(platform))


@router.post("", response_model=InstagramTargetAccountResponse)
def create_target_account(
    payload: InstagramTargetAccountCreateRequest,
) -> InstagramTargetAccountResponse:
    try:
        return create_instagram_target_account(payload.label, payload.username, payload.platform)
    except UniqueViolation as exc:
        raise HTTPException(status_code=409, detail="Target account sudah terdaftar") from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.delete("/{target_account_id}")
def remove_target_account(
    target_account_id: UUID,
    platform: PlatformName = "instagram",
) -> dict[str, bool]:
    deleted = delete_instagram_target_account(target_account_id, platform)
    if not deleted:
        raise HTTPException(status_code=404, detail="Instagram target account not found")
    return {"deleted": True}
