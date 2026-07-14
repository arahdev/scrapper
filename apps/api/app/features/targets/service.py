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
        account_type=payload.account_type,
        platform=platform,
    )
