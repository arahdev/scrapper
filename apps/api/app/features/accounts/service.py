from __future__ import annotations

from uuid import UUID

from fastapi import HTTPException

from app.clients.worker_client import WorkerClientError, get_platform_auth_status, post_platform_auth_action
from app.features.accounts.schemas import SocialAccountResponse
from app.features.accounts.repository import (
    create_social_account,
    delete_social_account,
    get_social_account,
    list_social_accounts,
    update_social_account,
)
from app.features.shared.platforms import PlatformName
from app.services.accounts.sessions import select_account_for_worker, update_account_from_auth_status


def list_accounts(platform: PlatformName = "instagram"):
    return list_social_accounts(platform)


def create_account(payload):
    return create_social_account(payload.label, payload.username, payload.platform)


def update_account(account_id: UUID, payload, platform: PlatformName = "instagram") -> SocialAccountResponse | None:
    return update_social_account(
        account_id,
        label=payload.label,
        username=payload.username,
        platform=platform,
    )


def delete_account(account_id: UUID, platform: PlatformName = "instagram") -> bool:
    return delete_social_account(account_id, platform)


def get_required_account(account_id: UUID, platform: PlatformName = "instagram") -> SocialAccountResponse:
    account = get_social_account(account_id, platform)
    if account is None:
        raise HTTPException(status_code=404, detail="Social account not found")
    return account


def update_account_from_auth_payload(
    account_id: UUID,
    payload: dict[str, object],
    platform: PlatformName = "instagram",
) -> SocialAccountResponse:
    updated = update_account_from_auth_status(account_id, payload, platform)
    if updated is None:
        raise HTTPException(status_code=404, detail="Social account not found")
    return updated


def select_worker_account(account_id: UUID, platform: PlatformName = "instagram") -> tuple[SocialAccountResponse, dict[str, object]]:
    account = get_required_account(account_id, platform)
    return account, select_account_for_worker(account)


def run_auth_action(
    account_id: UUID,
    action_path: str,
    platform: PlatformName = "instagram",
    payload: dict[str, object] | None = None,
) -> tuple[SocialAccountResponse, dict[str, object]]:
    account = get_required_account(account_id, platform)
    select_account_for_worker(account)
    auth_payload = post_platform_auth_action(account.platform, action_path, payload)
    updated = update_account_from_auth_payload(account_id, auth_payload, platform)
    return updated, auth_payload


def get_auth_status(
    account_id: UUID,
    action_path: str,
    platform: PlatformName = "instagram",
) -> tuple[SocialAccountResponse, dict[str, object]]:
    account = get_required_account(account_id, platform)
    select_account_for_worker(account)
    auth_payload = get_platform_auth_status(account.platform, action_path)
    updated = update_account_from_auth_payload(account_id, auth_payload, platform)
    return updated, auth_payload
