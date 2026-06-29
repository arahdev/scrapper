from datetime import UTC, datetime
from typing import Any
from uuid import UUID, uuid4

from app.db import db_connection
from app.schemas.platforms import PlatformName
from app.schemas.targets import InstagramTargetAccountResponse


def _row_to_target_account(row: tuple[Any, ...]) -> InstagramTargetAccountResponse:
    return InstagramTargetAccountResponse(
        id=row[0],
        platform=row[1],
        label=row[2],
        username=row[3],
        target_url=row[4],
        created_at=row[5],
        updated_at=row[6],
    )


def _normalize_username(username: str) -> str:
    normalized = username.strip().removeprefix("@").strip().strip("/")
    if not normalized:
        raise ValueError("Username target wajib diisi.")
    return normalized


def _build_target_url(platform: PlatformName, username: str) -> str:
    base_urls = {
        "instagram": "https://www.instagram.com",
        "twitter": "https://x.com",
        "threads": "https://www.threads.net",
    }
    return f"{base_urls[platform]}/{username}/"


def list_instagram_target_accounts(
    platform: PlatformName = "instagram",
) -> list[InstagramTargetAccountResponse]:
    with db_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                select id, platform, label, username, target_url, created_at, updated_at
                from instagram_target_accounts
                where platform = %s
                order by created_at asc
                """,
                (platform,),
            )
            return [_row_to_target_account(row) for row in cursor.fetchall()]


def create_instagram_target_account(
    label: str,
    username: str,
    platform: PlatformName = "instagram",
) -> InstagramTargetAccountResponse:
    timestamp = datetime.now(UTC)
    normalized_username = _normalize_username(username)
    cleaned_label = label.strip() or normalized_username
    target_url = _build_target_url(platform, normalized_username)

    with db_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                insert into instagram_target_accounts (
                    id, platform, label, username, target_url, created_at, updated_at
                ) values (%s, %s, %s, %s, %s, %s, %s)
                returning id, platform, label, username, target_url, created_at, updated_at
                """,
                (
                    uuid4(),
                    platform,
                    cleaned_label,
                    normalized_username,
                    target_url,
                    timestamp,
                    timestamp,
                ),
            )
            row = cursor.fetchone()
        connection.commit()

    return _row_to_target_account(row)


def delete_instagram_target_account(
    target_account_id: UUID,
    platform: PlatformName = "instagram",
) -> bool:
    with db_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                "delete from instagram_target_accounts where id = %s and platform = %s",
                (target_account_id, platform),
            )
            deleted = cursor.rowcount > 0
        connection.commit()
    return deleted
