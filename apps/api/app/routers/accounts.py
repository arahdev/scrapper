from uuid import UUID

from fastapi import APIRouter, HTTPException

from app.schemas.accounts import (
    InstagramAccountCreateRequest,
    InstagramAccountListResponse,
    InstagramAccountResponse,
    InstagramAccountUpdateRequest,
)
from app.schemas.platforms import PlatformName
from app.services.account_store import (
    create_instagram_account,
    delete_instagram_account,
    get_instagram_account,
    list_instagram_accounts,
    update_instagram_account,
    update_instagram_account_status,
)
from app.services.worker_client import (
    WorkerClientError,
    get_platform_auth_status,
    post_platform_auth_action,
    select_platform_account,
)

router = APIRouter(prefix="/instagram-accounts", tags=["instagram-accounts"])


@router.get("", response_model=InstagramAccountListResponse)
def list_accounts(platform: PlatformName = "instagram") -> InstagramAccountListResponse:
    return InstagramAccountListResponse(items=list_instagram_accounts(platform))


@router.post("", response_model=InstagramAccountResponse)
def create_account(payload: InstagramAccountCreateRequest) -> InstagramAccountResponse:
    return create_instagram_account(payload.label, payload.username, payload.platform)


@router.patch("/{account_id}", response_model=InstagramAccountResponse)
def patch_account(
    account_id: UUID,
    payload: InstagramAccountUpdateRequest,
    platform: PlatformName = "instagram",
) -> InstagramAccountResponse:
    account = update_instagram_account(
        account_id,
        label=payload.label,
        username=payload.username,
        platform=platform,
    )
    if account is None:
        raise HTTPException(status_code=404, detail="Instagram account not found")
    return account


@router.delete("/{account_id}")
def remove_account(account_id: UUID, platform: PlatformName = "instagram") -> dict[str, bool]:
    deleted = delete_instagram_account(account_id, platform)
    if not deleted:
        raise HTTPException(status_code=404, detail="Instagram account not found")
    return {"deleted": True}


def _get_required_account(account_id: UUID, platform: PlatformName = "instagram") -> InstagramAccountResponse:
    account = get_instagram_account(account_id, platform)
    if account is None:
        raise HTTPException(status_code=404, detail="Instagram account not found")
    return account


def _select_account_for_worker(account: InstagramAccountResponse) -> None:
    select_platform_account(account.platform, account.storage_state_path)


def _update_account_from_auth_status(
    account_id: UUID,
    payload: dict[str, object],
    platform: PlatformName = "instagram",
) -> InstagramAccountResponse:
    session_status = str(payload.get("status") or "UNKNOWN_ERROR")
    updated = update_instagram_account_status(account_id, session_status=session_status, platform=platform)
    if updated is None:
        raise HTTPException(status_code=404, detail="Instagram account not found")
    return updated


@router.post("/{account_id}/select")
def select_account(account_id: UUID, platform: PlatformName = "instagram") -> dict[str, object]:
    account = _get_required_account(account_id, platform)
    try:
        result = select_platform_account(account.platform, account.storage_state_path)
    except WorkerClientError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    return {"account": account, "worker": result}


@router.post("/{account_id}/auth/login/start")
def account_auth_login_start(account_id: UUID, platform: PlatformName = "instagram") -> dict[str, object]:
    account = _get_required_account(account_id, platform)
    try:
        _select_account_for_worker(account)
        payload = post_platform_auth_action(account.platform, "/auth/login/start")
        updated = _update_account_from_auth_status(account_id, payload, platform)
    except WorkerClientError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    return {"account": updated, "auth": payload}


@router.get("/{account_id}/auth/login/status")
def account_auth_login_status(account_id: UUID, platform: PlatformName = "instagram") -> dict[str, object]:
    account = _get_required_account(account_id, platform)
    try:
        _select_account_for_worker(account)
        payload = get_platform_auth_status(account.platform, "/auth/login/status")
        updated = _update_account_from_auth_status(account_id, payload, platform)
    except WorkerClientError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    return {"account": updated, "auth": payload}


@router.post("/{account_id}/auth/login/save")
def account_auth_login_save(account_id: UUID, platform: PlatformName = "instagram") -> dict[str, object]:
    account = _get_required_account(account_id, platform)
    try:
        _select_account_for_worker(account)
        payload = post_platform_auth_action(account.platform, "/auth/login/save")
        updated = _update_account_from_auth_status(account_id, payload, platform)
    except WorkerClientError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    return {"account": updated, "auth": payload}


@router.post("/{account_id}/auth/login/cancel")
def account_auth_login_cancel(account_id: UUID, platform: PlatformName = "instagram") -> dict[str, object]:
    account = _get_required_account(account_id, platform)
    try:
        _select_account_for_worker(account)
        payload = post_platform_auth_action(account.platform, "/auth/login/cancel")
        updated = _update_account_from_auth_status(account_id, payload, platform)
    except WorkerClientError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    return {"account": updated, "auth": payload}


@router.get("/{account_id}/auth/session/check")
def account_auth_session_check(account_id: UUID, platform: PlatformName = "instagram") -> dict[str, object]:
    account = _get_required_account(account_id, platform)
    try:
        _select_account_for_worker(account)
        payload = get_platform_auth_status(account.platform, "/auth/session/check")
        updated = _update_account_from_auth_status(account_id, payload, platform)
    except WorkerClientError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    return {"account": updated, "auth": payload}


@router.post("/{account_id}/auth/logout")
def account_auth_logout(account_id: UUID, platform: PlatformName = "instagram") -> dict[str, object]:
    account = _get_required_account(account_id, platform)
    try:
        _select_account_for_worker(account)
        payload = post_platform_auth_action(account.platform, "/auth/logout")
        updated = _update_account_from_auth_status(account_id, payload, platform)
    except WorkerClientError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    return {"account": updated, "auth": payload}
