from datetime import UTC, datetime
from typing import Any
from uuid import UUID, uuid4

from app.db import db_connection
from app.schemas.targets import InstagramTargetAccountResponse


def _row_to_target_account(row: tuple[Any, ...]) -> InstagramTargetAccountResponse:
    return InstagramTargetAccountResponse(
        id=row[0],
        label=row[1],
        username=row[2],
        target_url=row[3],
        created_at=row[4],
        updated_at=row[5],
    )


def _normalize_username(username: str) -> str:
    normalized = username.strip().removeprefix("@").strip().strip("/")
    if not normalized:
        raise ValueError("Username target wajib diisi.")
    return normalized


def _build_target_url(username: str) -> str:
    return f"https://www.instagram.com/{username}/"


def list_instagram_target_accounts() -> list[InstagramTargetAccountResponse]:
    with db_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                select id, label, username, target_url, created_at, updated_at
                from instagram_target_accounts
                order by created_at asc
                """
            )
            return [_row_to_target_account(row) for row in cursor.fetchall()]


def create_instagram_target_account(label: str, username: str) -> InstagramTargetAccountResponse:
    timestamp = datetime.now(UTC)
    normalized_username = _normalize_username(username)
    cleaned_label = label.strip() or normalized_username
    target_url = _build_target_url(normalized_username)

    with db_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                insert into instagram_target_accounts (
                    id, label, username, target_url, created_at, updated_at
                ) values (%s, %s, %s, %s, %s, %s)
                returning id, label, username, target_url, created_at, updated_at
                """,
                (
                    uuid4(),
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


def delete_instagram_target_account(target_account_id: UUID) -> bool:
    with db_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                "delete from instagram_target_accounts where id = %s",
                (target_account_id,),
            )
            deleted = cursor.rowcount > 0
        connection.commit()
    return deleted
