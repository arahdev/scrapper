from datetime import UTC, datetime
from typing import Any
from uuid import UUID, uuid4

from app.db import db_connection
from app.schemas.accounts import InstagramAccountResponse


def _row_to_account(row: tuple[Any, ...]) -> InstagramAccountResponse:
    return InstagramAccountResponse(
        id=row[0],
        account_key=row[1],
        label=row[2],
        username=row[3],
        storage_state_path=row[4],
        session_status=row[5],
        last_checked_at=row[6],
        created_at=row[7],
        updated_at=row[8],
    )


def list_instagram_accounts() -> list[InstagramAccountResponse]:
    with db_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                select id, account_key, label, username, storage_state_path, session_status,
                       last_checked_at, created_at, updated_at
                from instagram_accounts
                order by created_at asc
                """
            )
            return [_row_to_account(row) for row in cursor.fetchall()]


def get_instagram_account(account_id: UUID) -> InstagramAccountResponse | None:
    with db_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                select id, account_key, label, username, storage_state_path, session_status,
                       last_checked_at, created_at, updated_at
                from instagram_accounts
                where id = %s
                """,
                (account_id,),
            )
            row = cursor.fetchone()
    return _row_to_account(row) if row else None


def create_instagram_account(label: str, username: str | None) -> InstagramAccountResponse:
    account_id = uuid4()
    timestamp = datetime.now(UTC)
    account_key = str(account_id)
    storage_state_path = f"storage/instagram/accounts/{account_key}/storage_state.json"

    with db_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                insert into instagram_accounts (
                    id, account_key, label, username, storage_state_path, session_status,
                    last_checked_at, created_at, updated_at
                ) values (%s, %s, %s, %s, %s, %s, %s, %s, %s)
                returning id, account_key, label, username, storage_state_path, session_status,
                          last_checked_at, created_at, updated_at
                """,
                (
                    account_id,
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


def update_instagram_account(account_id: UUID, *, label: str | None, username: str | None) -> InstagramAccountResponse | None:
    existing = get_instagram_account(account_id)
    if existing is None:
        return None

    next_label = label.strip() if label is not None else existing.label
    next_username = (username or "").strip() or None if username is not None else existing.username
    timestamp = datetime.now(UTC)

    with db_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                update instagram_accounts
                set label = %s,
                    username = %s,
                    updated_at = %s
                where id = %s
                returning id, account_key, label, username, storage_state_path, session_status,
                          last_checked_at, created_at, updated_at
                """,
                (next_label, next_username, timestamp, account_id),
            )
            row = cursor.fetchone()
        connection.commit()

    return _row_to_account(row) if row else None


def delete_instagram_account(account_id: UUID) -> bool:
    with db_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute("delete from instagram_accounts where id = %s", (account_id,))
            deleted = cursor.rowcount > 0
        connection.commit()
    return deleted


def update_instagram_account_status(account_id: UUID, *, session_status: str) -> InstagramAccountResponse | None:
    timestamp = datetime.now(UTC)
    with db_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                update instagram_accounts
                set session_status = %s,
                    last_checked_at = %s,
                    updated_at = %s
                where id = %s
                returning id, account_key, label, username, storage_state_path, session_status,
                          last_checked_at, created_at, updated_at
                """,
                (session_status, timestamp, timestamp, account_id),
            )
            row = cursor.fetchone()
        connection.commit()
    return _row_to_account(row) if row else None
