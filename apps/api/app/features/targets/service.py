from app.repositories.target_account_repository import (
    create_social_target_account,
    delete_social_target_account,
    list_social_target_accounts,
)


def list_target_accounts(platform="instagram"):
    return list_social_target_accounts(platform)


def create_target_account(payload):
    return create_social_target_account(payload.label, payload.username, payload.platform)


def delete_target_account(target_account_id: int, platform="instagram") -> bool:
    return delete_social_target_account(target_account_id, platform)
