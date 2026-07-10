from typing import Any
from uuid import UUID

from app.features.accounts.schemas import SocialAccountResponse
from app.features.shared.platforms import PlatformName
from app.repositories.account_repository import update_social_account_status
from app.clients.worker_client import get_platform_auth_status, select_platform_account


def select_account_for_worker(account: SocialAccountResponse) -> dict[str, Any]:
    return select_platform_account(account.platform, account.storage_state_path)


def update_account_from_auth_status(
    account_id: UUID,
    payload: dict[str, object],
    platform: PlatformName = "instagram",
) -> SocialAccountResponse | None:
    session_status = str(payload.get("status") or "UNKNOWN_ERROR")
    return update_social_account_status(
        account_id,
        session_status=session_status,
        platform=platform,
    )


def check_saved_session_for_account(account: SocialAccountResponse) -> dict[str, Any]:
    select_account_for_worker(account)
    payload = get_platform_auth_status(account.platform, "/auth/session/check")
    update_account_from_auth_status(account.id, payload, account.platform)
    return payload


def ensure_valid_account_session(account: SocialAccountResponse) -> None:
    payload = check_saved_session_for_account(account)
    session_status = str(payload.get("status") or "UNKNOWN_ERROR")
    if session_status != "VALID":
        raise ValueError(f"Session untuk social account ini tidak valid: {session_status}")
