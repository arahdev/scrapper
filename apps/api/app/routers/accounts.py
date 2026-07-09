from uuid import UUID

from fastapi import APIRouter, HTTPException

from app.response import created_response, success_response
from app.schemas.response import ApiSuccessResponse, STANDARD_ERROR_RESPONSES
from app.schemas.accounts import (
    SocialAccountCreateRequest,
    SocialAccountListResponse,
    SocialAccountResponse,
    SocialAccountSessionImportRequest,
    SocialAccountUpdateRequest,
)
from app.schemas.platforms import PlatformName
from app.services.accounts.sessions import (
    select_account_for_worker,
    update_account_from_auth_status,
)
from app.repositories.account_repository import (
    create_social_account,
    delete_social_account,
    get_social_account,
    list_social_accounts,
    update_social_account,
)
from app.clients.worker_client import (
    WorkerClientError,
    get_platform_auth_status,
    post_platform_auth_action,
)

router = APIRouter(prefix="/social-accounts", tags=["social-accounts"], responses=STANDARD_ERROR_RESPONSES)


@router.get("", response_model=ApiSuccessResponse[SocialAccountListResponse])
def list_accounts(platform: PlatformName = "instagram"):
    try:
        return success_response(
            SocialAccountListResponse(items=list_social_accounts(platform)),
            message="Daftar social account berhasil diambil.",
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("", response_model=ApiSuccessResponse[SocialAccountResponse], status_code=201)
def create_account(payload: SocialAccountCreateRequest):
    try:
        return created_response(
            create_social_account(payload.label, payload.username, payload.platform),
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
        account = update_social_account(
            account_id,
            label=payload.label,
            username=payload.username,
            platform=platform,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if account is None:
        raise HTTPException(status_code=404, detail="Social account not found")
    return success_response(account, message="Social account berhasil diperbarui.")


@router.delete("/{account_id}", response_model=ApiSuccessResponse[dict[str, bool]])
def remove_account(account_id: UUID, platform: PlatformName = "instagram"):
    try:
        deleted = delete_social_account(account_id, platform)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if not deleted:
        raise HTTPException(status_code=404, detail="Social account not found")
    return success_response({"deleted": True}, message="Social account berhasil dihapus.")


def _get_required_account(account_id: UUID, platform: PlatformName = "instagram") -> SocialAccountResponse:
    try:
        account = get_social_account(account_id, platform)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if account is None:
        raise HTTPException(status_code=404, detail="Social account not found")
    return account


def _update_account_from_auth_status(
    account_id: UUID,
    payload: dict[str, object],
    platform: PlatformName = "instagram",
) -> SocialAccountResponse:
    updated = update_account_from_auth_status(account_id, payload, platform)
    if updated is None:
        raise HTTPException(status_code=404, detail="Social account not found")
    return updated


@router.post("/{account_id}/select", response_model=ApiSuccessResponse[dict[str, object]])
def select_account(account_id: UUID, platform: PlatformName = "instagram") -> dict[str, object]:
    account = _get_required_account(account_id, platform)
    try:
        result = select_account_for_worker(account)
    except WorkerClientError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    return success_response(
        {"account": account, "worker": result},
        message="Social account berhasil dipilih.",
    )


@router.post("/{account_id}/auth/login/start", response_model=ApiSuccessResponse[dict[str, object]])
def account_auth_login_start(account_id: UUID, platform: PlatformName = "instagram") -> dict[str, object]:
    account = _get_required_account(account_id, platform)
    try:
        select_account_for_worker(account)
        payload = post_platform_auth_action(account.platform, "/auth/login/start")
        updated = _update_account_from_auth_status(account_id, payload, platform)
    except WorkerClientError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    return success_response(
        {"account": updated, "auth": payload},
        message="Login social account berhasil dimulai.",
    )


@router.get("/{account_id}/auth/login/status", response_model=ApiSuccessResponse[dict[str, object]])
def account_auth_login_status(account_id: UUID, platform: PlatformName = "instagram") -> dict[str, object]:
    account = _get_required_account(account_id, platform)
    try:
        select_account_for_worker(account)
        payload = get_platform_auth_status(account.platform, "/auth/login/status")
        updated = _update_account_from_auth_status(account_id, payload, platform)
    except WorkerClientError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    return success_response(
        {"account": updated, "auth": payload},
        message="Status login social account berhasil diambil.",
    )


@router.post("/{account_id}/auth/login/save", response_model=ApiSuccessResponse[dict[str, object]])
def account_auth_login_save(account_id: UUID, platform: PlatformName = "instagram") -> dict[str, object]:
    account = _get_required_account(account_id, platform)
    try:
        select_account_for_worker(account)
        payload = post_platform_auth_action(account.platform, "/auth/login/save")
        updated = _update_account_from_auth_status(account_id, payload, platform)
    except WorkerClientError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    return success_response(
        {"account": updated, "auth": payload},
        message="Session login social account berhasil disimpan.",
    )


@router.post("/{account_id}/auth/login/cancel", response_model=ApiSuccessResponse[dict[str, object]])
def account_auth_login_cancel(account_id: UUID, platform: PlatformName = "instagram") -> dict[str, object]:
    account = _get_required_account(account_id, platform)
    try:
        select_account_for_worker(account)
        payload = post_platform_auth_action(account.platform, "/auth/login/cancel")
        updated = _update_account_from_auth_status(account_id, payload, platform)
    except WorkerClientError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    return success_response(
        {"account": updated, "auth": payload},
        message="Login social account berhasil dibatalkan.",
    )


@router.get("/{account_id}/auth/session/check", response_model=ApiSuccessResponse[dict[str, object]])
def account_auth_session_check(account_id: UUID, platform: PlatformName = "instagram") -> dict[str, object]:
    account = _get_required_account(account_id, platform)
    try:
        select_account_for_worker(account)
        payload = get_platform_auth_status(account.platform, "/auth/session/check")
        updated = _update_account_from_auth_status(account_id, payload, platform)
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
    account = _get_required_account(account_id, platform)
    try:
        select_account_for_worker(account)
        auth_payload = post_platform_auth_action(
            account.platform,
            "/auth/session/import",
            payload.model_dump(),
        )
        updated = _update_account_from_auth_status(account_id, auth_payload, platform)
    except WorkerClientError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    return success_response(
        {"account": updated, "auth": auth_payload},
        message="Session social account berhasil diimpor.",
    )


@router.post("/{account_id}/auth/logout", response_model=ApiSuccessResponse[dict[str, object]])
def account_auth_logout(account_id: UUID, platform: PlatformName = "instagram") -> dict[str, object]:
    account = _get_required_account(account_id, platform)
    try:
        select_account_for_worker(account)
        payload = post_platform_auth_action(account.platform, "/auth/logout")
        updated = _update_account_from_auth_status(account_id, payload, platform)
    except WorkerClientError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    return success_response(
        {"account": updated, "auth": payload},
        message="Logout social account berhasil.",
    )
