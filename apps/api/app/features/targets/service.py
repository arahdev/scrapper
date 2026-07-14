from app.features.targets.repository import (
    create_social_target_account,
    delete_social_target_account,
    list_social_target_accounts,
    update_target_account_comments_enabled as update_target_account_comments_enabled_repo,
)


def list_target_accounts(platform="instagram"):
    return list_social_target_accounts(platform)


def create_target_account(payload):
    return create_social_target_account(payload.label, payload.username, payload.platform)


def delete_target_account(target_account_id: int, platform="instagram") -> bool:
    return delete_social_target_account(target_account_id, platform)


def update_target_account_comments_enabled(
    target_account_id: int,
    comments_enabled: bool,
    platform="instagram",
):
    return update_target_account_comments_enabled_repo(
        target_account_id,
        comments_enabled=comments_enabled,
        platform=platform,
    )
