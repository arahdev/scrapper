from __future__ import annotations

from fastapi import APIRouter, HTTPException
from psycopg.errors import UniqueViolation

from app.features.targets.schemas import (
    SocialTargetAccountCreateRequest,
    SocialTargetAccountListResponse,
    SocialTargetAccountProfileSyncRequest,
    SocialTargetAccountProfileSyncResponse,
    SocialTargetAccountResponse,
    SocialTargetAccountUpdateRequest,
)
from app.features.targets.service import (
    create_target_account,
    delete_target_account,
    list_target_accounts,
    sync_target_profiles,
    update_target_account as update_target_account_service,
)
from app.features.shared.platforms import PlatformName
from app.features.shared.response import ApiSuccessResponse, STANDARD_ERROR_RESPONSES
from app.response import created_response, success_response

router = APIRouter(
    prefix="/social-target-accounts",
    tags=["social-target-accounts"],
    responses=STANDARD_ERROR_RESPONSES,
)


@router.get("", response_model=ApiSuccessResponse[SocialTargetAccountListResponse])
def list_target_accounts_route(
    platform: PlatformName = "instagram",
    include_inactive: bool = False,
):
    try:
        return success_response(
            SocialTargetAccountListResponse(
                items=list_target_accounts(platform, include_inactive=include_inactive)
            ),
            message="Daftar target account berhasil diambil.",
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("", response_model=ApiSuccessResponse[SocialTargetAccountResponse], status_code=201)
def create_target_account_route(
    payload: SocialTargetAccountCreateRequest,
):
    try:
        return created_response(
            create_target_account(payload),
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
        deleted = delete_target_account(target_account_id, platform)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if not deleted:
        raise HTTPException(status_code=404, detail="Social target account not found")
    return success_response({"deleted": True}, message="Target account berhasil dihapus.")


@router.patch("/{target_account_id}", response_model=ApiSuccessResponse[SocialTargetAccountResponse])
def update_target_account(
    target_account_id: int,
    payload: SocialTargetAccountUpdateRequest,
    platform: PlatformName = "instagram",
):
    try:
        updated = update_target_account_service(target_account_id, payload, platform=platform)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except UniqueViolation as exc:
        raise HTTPException(status_code=409, detail="Target account sudah terdaftar") from exc
    if updated is None:
        raise HTTPException(status_code=404, detail="Social target account not found")
    return success_response(updated, message="Target account berhasil diperbarui.")


@router.post("/sync-profile", response_model=ApiSuccessResponse[SocialTargetAccountProfileSyncResponse])
def sync_target_profiles_route(payload: SocialTargetAccountProfileSyncRequest):
    try:
        result = sync_target_profiles(payload)
    except ValueError as exc:
        detail = str(exc)
        if detail in {"Social extraction config not found"}:
            raise HTTPException(status_code=404, detail=detail) from exc
        if detail.startswith("Session untuk social account ini tidak valid:"):
            raise HTTPException(status_code=409, detail=detail) from exc
        raise HTTPException(status_code=400, detail=detail) from exc
    return success_response(result, message="Sinkronisasi profile target selesai.")
