from __future__ import annotations

from datetime import UTC, datetime
from uuid import uuid4

from app.clients.worker_client import execute_platform_job
from app.features.jobs.repository import get_social_account
from app.features.targets.repository import (
    get_social_target_account,
    update_social_target_account_profile,
)
from app.features.targets.schemas import (
    SocialTargetAccountProfileSyncItemResponse,
    SocialTargetAccountProfileSyncResponse,
)
from app.repositories.extraction_config_repository import get_extraction_config
from app.services.accounts.sessions import ensure_valid_account_session
from app.services.extraction_profiles import build_extraction_profile_payload
from app.services.media_storage import store_instagram_profile_picture_for_target

from app.features.targets.repository import (
    create_social_target_account,
    delete_social_target_account,
    list_social_target_accounts,
    update_social_target_account as update_social_target_account_repo,
)


def list_target_accounts(platform="instagram", include_inactive: bool = False):
    return list_social_target_accounts(platform, include_only_active=not include_inactive)


def create_target_account(payload):
    return create_social_target_account(
        payload.label,
        payload.username,
        payload.account_type,
        payload.platform,
        geo_context=payload.geo_context,
        comments_enabled=payload.comments_enabled,
        comments_crawl_mode=payload.comments_crawl_mode,
        comments_min_count=payload.comments_min_count,
    )


def delete_target_account(target_account_id: int, platform="instagram") -> bool:
    return delete_social_target_account(target_account_id, platform)


def update_target_account(
    target_account_id: int,
    payload,
    platform="instagram",
):
    return update_social_target_account_repo(
        target_account_id,
        label=payload.label,
        username=payload.username,
        is_active=payload.is_active,
        comments_enabled=payload.comments_enabled,
        comments_crawl_mode=payload.comments_crawl_mode,
        comments_min_count=payload.comments_min_count,
        account_type=payload.account_type,
        geo_context=payload.geo_context,
        geo_context_is_set="geo_context" in payload.model_fields_set,
        platform=platform,
    )


def get_target_account_profile_picture_url(target_account_id: int, platform="instagram") -> str:
    target = get_social_target_account(target_account_id, platform)
    if target is None:
        raise ValueError("Social target account not found")
    profile_picture_url = (target.profile_picture_url or "").strip()
    if not profile_picture_url:
        raise ValueError("Gambar profile tidak ditemukan.")
    return profile_picture_url


def _to_int(value) -> int | None:
    if value is None:
        return None
    text = str(value).strip()
    if not text:
        return None
    try:
        return int(text.replace(",", ""))
    except ValueError:
        return None


def sync_target_profiles(payload) -> SocialTargetAccountProfileSyncResponse:
    account = get_social_account(payload.account_id, payload.platform)
    if account is None:
        raise ValueError("Social account not found")
    ensure_valid_account_session(account)

    config = get_extraction_config(payload.extraction_config_id, payload.platform)
    if config is None:
        raise ValueError("Social extraction config not found")
    if config.extraction_mode != "profile":
        raise ValueError("Extraction config mode mismatch")
    if not payload.target_account_ids:
        raise ValueError("Pilih minimal satu target account.")

    extraction_profile = build_extraction_profile_payload(config)
    items: list[SocialTargetAccountProfileSyncItemResponse] = []
    for target_account_id in payload.target_account_ids:
        target = get_social_target_account(target_account_id, payload.platform)
        if target is None:
            items.append(
                SocialTargetAccountProfileSyncItemResponse(
                    target_account_id=target_account_id,
                    username="-",
                    status="failed",
                    message="Social target account not found",
                    target=None,
                )
            )
            continue

        try:
            worker_result = execute_platform_job(
                payload.platform,
                {
                    "job_id": str(uuid4()),
                    "account_id": str(payload.account_id),
                    "service": payload.platform,
                    "target_url": target.target_url,
                    "status": "running",
                    "created_at": datetime.now(UTC).isoformat(),
                    "extraction_mode": "profile",
                    "extraction_profile": extraction_profile,
                    "execution_options": None,
                },
                storage_state_path=account.storage_state_path,
            )
            if str(worker_result.get("status") or "").lower() != "succeeded":
                raise ValueError(str(worker_result.get("error") or "Worker gagal mengekstrak profile target."))
            raw_rows = []
            if isinstance(worker_result.get("result"), dict):
                raw_rows = list(worker_result["result"].get("raw_rows") or [])
            row = raw_rows[0] if raw_rows else {}
            profile_picture_url = store_instagram_profile_picture_for_target(
                platform=payload.platform,
                target_account_id=target.id,
                profile_picture_url=str(row.get("profile_picture_url") or "").strip() or None,
            )
            updated = update_social_target_account_profile(
                target.id,
                platform=payload.platform,
                profile_picture_url=profile_picture_url,
                post_count=_to_int(row.get("post_count")),
                follower_count=_to_int(row.get("follower_count")),
                following_count=_to_int(row.get("following_count")),
                profile_description=str(row.get("profile_description") or "").strip() or None,
            )
            items.append(
                SocialTargetAccountProfileSyncItemResponse(
                    target_account_id=target.id,
                    username=target.username,
                    status="succeeded",
                    message="Profile target berhasil disinkronkan.",
                    target=updated,
                )
            )
        except Exception as exc:
            items.append(
                SocialTargetAccountProfileSyncItemResponse(
                    target_account_id=target.id,
                    username=target.username,
                    status="failed",
                    message=str(exc),
                    target=None,
                )
            )

    synced_count = sum(1 for item in items if item.status == "succeeded")
    failed_count = len(items) - synced_count
    return SocialTargetAccountProfileSyncResponse(
        items=items,
        synced_count=synced_count,
        failed_count=failed_count,
    )
