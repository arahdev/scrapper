from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, HTTPException

from app.clients.worker_client import WorkerClientError
from app.features.accounts.schemas import (
    SocialAccountCreateRequest,
    SocialAccountListResponse,
    SocialAccountResponse,
    SocialAccountSessionImportRequest,
    SocialAccountUpdateRequest,
)
from app.features.accounts.service import (
    create_account,
    delete_account,
    get_auth_status,
    list_accounts,
    run_auth_action,
    select_worker_account,
    update_account,
)
from app.features.shared.platforms import PlatformName
from app.features.shared.response import ApiSuccessResponse, STANDARD_ERROR_RESPONSES
from app.response import created_response, success_response

router = APIRouter(prefix="/social-accounts", tags=["social-accounts"], responses=STANDARD_ERROR_RESPONSES)


@router.get("", response_model=ApiSuccessResponse[SocialAccountListResponse])
def list_accounts_route(platform: PlatformName = "instagram"):
    try:
        return success_response(
            SocialAccountListResponse(items=list_accounts(platform)),
            message="Daftar social account berhasil diambil.",
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("", response_model=ApiSuccessResponse[SocialAccountResponse], status_code=201)
def create_account_route(payload: SocialAccountCreateRequest):
    try:
        return created_response(
            create_account(payload),
            message="Social account berhasil dibuat.",
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.patch("/{account_id}", response_model=ApiSuccessResponse[SocialAccountResponse])
def patch_account(
    account_id: UUID,
    payload: SocialAccountUpdateRequest,
    platform: PlatformName = "instagram",
) -> object:
    try:
        account = update_account(account_id, payload, platform)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if account is None:
        raise HTTPException(status_code=404, detail="Social account not found")
    return success_response(account, message="Social account berhasil diperbarui.")


@router.delete("/{account_id}", response_model=ApiSuccessResponse[dict[str, bool]])
def remove_account(account_id: UUID, platform: PlatformName = "instagram"):
    try:
        deleted = delete_account(account_id, platform)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if not deleted:
        raise HTTPException(status_code=404, detail="Social account not found")
    return success_response({"deleted": True}, message="Social account berhasil dihapus.")


@router.post("/{account_id}/select", response_model=ApiSuccessResponse[dict[str, object]])
def select_account(account_id: UUID, platform: PlatformName = "instagram") -> dict[str, object]:
    try:
        account, result = select_worker_account(account_id, platform)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except WorkerClientError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    return success_response(
        {"account": account, "worker": result},
        message="Social account berhasil dipilih.",
    )


@router.post("/{account_id}/auth/login/start", response_model=ApiSuccessResponse[dict[str, object]])
def account_auth_login_start(account_id: UUID, platform: PlatformName = "instagram") -> dict[str, object]:
    try:
        updated, payload = run_auth_action(account_id, "/auth/login/start", platform)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except WorkerClientError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    return success_response({"account": updated, "auth": payload}, message="Login social account berhasil dimulai.")


@router.get("/{account_id}/auth/login/status", response_model=ApiSuccessResponse[dict[str, object]])
def account_auth_login_status(account_id: UUID, platform: PlatformName = "instagram") -> dict[str, object]:
    try:
        updated, payload = get_auth_status(account_id, "/auth/login/status", platform)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except WorkerClientError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    return success_response(
        {"account": updated, "auth": payload},
        message="Status login social account berhasil diambil.",
    )


@router.post("/{account_id}/auth/login/save", response_model=ApiSuccessResponse[dict[str, object]])
def account_auth_login_save(account_id: UUID, platform: PlatformName = "instagram") -> dict[str, object]:
    try:
        updated, payload = run_auth_action(account_id, "/auth/login/save", platform)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except WorkerClientError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    return success_response(
        {"account": updated, "auth": payload},
        message="Session login social account berhasil disimpan.",
    )


@router.post("/{account_id}/auth/login/cancel", response_model=ApiSuccessResponse[dict[str, object]])
def account_auth_login_cancel(account_id: UUID, platform: PlatformName = "instagram") -> dict[str, object]:
    try:
        updated, payload = run_auth_action(account_id, "/auth/login/cancel", platform)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except WorkerClientError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    return success_response({"account": updated, "auth": payload}, message="Login social account berhasil dibatalkan.")


@router.get("/{account_id}/auth/session/check", response_model=ApiSuccessResponse[dict[str, object]])
def account_auth_session_check(account_id: UUID, platform: PlatformName = "instagram") -> dict[str, object]:
    try:
        updated, payload = get_auth_status(account_id, "/auth/session/check", platform)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except WorkerClientError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    return success_response(
        {"account": updated, "auth": payload},
        message="Status session social account berhasil diperiksa.",
    )


@router.post("/{account_id}/auth/session/import", response_model=ApiSuccessResponse[dict[str, object]])
def account_auth_session_import(
    account_id: UUID,
    payload: SocialAccountSessionImportRequest,
    platform: PlatformName = "instagram",
) -> dict[str, object]:
    try:
        updated, auth_payload = run_auth_action(
            account_id,
            "/auth/session/import",
            platform,
            payload.model_dump(),
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except WorkerClientError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    return success_response(
        {"account": updated, "auth": auth_payload},
        message="Session social account berhasil diimpor.",
    )


@router.post("/{account_id}/auth/logout", response_model=ApiSuccessResponse[dict[str, object]])
def account_auth_logout(account_id: UUID, platform: PlatformName = "instagram") -> dict[str, object]:
    try:
        updated, payload = run_auth_action(account_id, "/auth/logout", platform)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except WorkerClientError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    return success_response({"account": updated, "auth": payload}, message="Logout social account berhasil.")
