from datetime import UTC, datetime
from typing import Any
from uuid import UUID, uuid4

from app.db import db_connection
from app.features.accounts.schemas import SocialAccountResponse
from app.features.shared.platforms import PlatformName
from app.repositories.platform_repository import require_social_platform


def _row_to_account(row: tuple[Any, ...]) -> SocialAccountResponse:
    return SocialAccountResponse(
        id=row[0],
        platform=row[1],
        account_key=row[2],
        label=row[3],
        username=row[4],
        storage_state_path=row[5],
        session_status=row[6],
        last_checked_at=row[7],
        created_at=row[8],
        updated_at=row[9],
    )


def list_social_accounts(platform: PlatformName = "instagram") -> list[SocialAccountResponse]:
    require_social_platform(platform)
    with db_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                select id, platform, account_key, label, username, storage_state_path, session_status,
                       last_checked_at, created_at, updated_at
                from social_source_accounts
                where platform = %s
                order by created_at asc
                """,
                (platform,),
            )
            return [_row_to_account(row) for row in cursor.fetchall()]


def get_social_account(account_id: UUID, platform: PlatformName = "instagram") -> SocialAccountResponse | None:
    require_social_platform(platform)
    with db_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                select id, platform, account_key, label, username, storage_state_path, session_status,
                       last_checked_at, created_at, updated_at
                from social_source_accounts
                where id = %s and platform = %s
                """,
                (account_id, platform),
            )
            row = cursor.fetchone()
    return _row_to_account(row) if row else None


def create_social_account(
    label: str,
    username: str | None,
    platform: PlatformName = "instagram",
) -> SocialAccountResponse:
    require_social_platform(platform)
    account_id = uuid4()
    timestamp = datetime.now(UTC)
    account_key = str(account_id)
    storage_state_path = f"storage/{platform}/accounts/{account_key}/storage_state.json"

    with db_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                insert into social_source_accounts (
                    id, platform, account_key, label, username, storage_state_path, session_status,
                    last_checked_at, created_at, updated_at
                ) values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                returning id, platform, account_key, label, username, storage_state_path, session_status,
                          last_checked_at, created_at, updated_at
                """,
                (
                    account_id,
                    platform,
                    account_key,
                    label.strip(),
                    (username or "").strip() or None,
                    storage_state_path,
                    "SESSION_NOT_FOUND",
                    None,
                    timestamp,
                    timestamp,
                ),
            )
            row = cursor.fetchone()
        connection.commit()

    return _row_to_account(row)


def update_social_account(
    account_id: UUID,
    *,
    label: str | None,
    username: str | None,
    platform: PlatformName = "instagram",
) -> SocialAccountResponse | None:
    require_social_platform(platform)
    existing = get_social_account(account_id, platform)
    if existing is None:
        return None

    next_label = label.strip() if label is not None else existing.label
    next_username = (username or "").strip() or None if username is not None else existing.username
    timestamp = datetime.now(UTC)

    with db_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                update social_source_accounts
                set label = %s,
                    username = %s,
                    updated_at = %s
                where id = %s and platform = %s
                returning id, platform, account_key, label, username, storage_state_path, session_status,
                          last_checked_at, created_at, updated_at
                """,
                (next_label, next_username, timestamp, account_id, platform),
            )
            row = cursor.fetchone()
        connection.commit()

    return _row_to_account(row) if row else None


def delete_social_account(account_id: UUID, platform: PlatformName = "instagram") -> bool:
    require_social_platform(platform)
    with db_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                "delete from social_source_accounts where id = %s and platform = %s",
                (account_id, platform),
            )
            deleted = cursor.rowcount > 0
        connection.commit()
    return deleted


def update_social_account_status(
    account_id: UUID,
    *,
    session_status: str,
    platform: PlatformName = "instagram",
) -> SocialAccountResponse | None:
    require_social_platform(platform)
    timestamp = datetime.now(UTC)
    with db_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                update social_source_accounts
                set session_status = %s,
                    last_checked_at = %s,
                    updated_at = %s
                where id = %s and platform = %s
                returning id, platform, account_key, label, username, storage_state_path, session_status,
                          last_checked_at, created_at, updated_at
                """,
                (session_status, timestamp, timestamp, account_id, platform),
            )
            row = cursor.fetchone()
        connection.commit()
    return _row_to_account(row) if row else None
