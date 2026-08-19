from __future__ import annotations

from datetime import UTC, datetime
from typing import Any
from uuid import UUID, uuid4

from app.db import db_connection


def create_refresh_token(
    *,
    user_id: UUID,
    token_hash: str,
    expires_at: datetime,
    totp_verified: bool = False,
) -> UUID:
    token_id = uuid4()
    now = datetime.now(UTC)
    with db_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                insert into app_refresh_tokens (
                    id, user_id, token_hash, expires_at, last_used_at,
                    revoked_at, replaced_by_token_id, totp_verified, created_at, updated_at
                ) values (%s, %s, %s, %s, null, null, null, %s, %s, %s)
                """,
                (token_id, user_id, token_hash, expires_at, totp_verified, now, now),
            )
        connection.commit()
    return token_id


def get_refresh_token(token_hash: str) -> dict[str, Any] | None:
    with db_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                select id, user_id, token_hash, expires_at, last_used_at,
                       revoked_at, replaced_by_token_id, coalesce(totp_verified, false),
                       created_at, updated_at
                from app_refresh_tokens
                where token_hash = %s
                """,
                (token_hash,),
            )
            row = cursor.fetchone()
    if not row:
        return None
    return {
        "id": row[0],
        "user_id": row[1],
        "token_hash": row[2],
        "expires_at": row[3],
        "last_used_at": row[4],
        "revoked_at": row[5],
        "replaced_by_token_id": row[6],
        "totp_verified": bool(row[7]),
        "created_at": row[8],
        "updated_at": row[9],
    }


def replace_refresh_token(*, token_id: UUID, replacement_token_id: UUID) -> None:
    now = datetime.now(UTC)
    with db_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                update app_refresh_tokens
                set revoked_at = %s,
                    replaced_by_token_id = %s,
                    last_used_at = %s,
                    updated_at = %s
                where id = %s
                """,
                (now, replacement_token_id, now, now, token_id),
            )
        connection.commit()


def revoke_refresh_token(token_hash: str) -> None:
    now = datetime.now(UTC)
    with db_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                update app_refresh_tokens
                set revoked_at = coalesce(revoked_at, %s),
                    last_used_at = %s,
                    updated_at = %s
                where token_hash = %s
                """,
                (now, now, now, token_hash),
            )
        connection.commit()


def revoke_refresh_tokens_for_user(user_id: UUID) -> None:
    now = datetime.now(UTC)
    with db_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                update app_refresh_tokens
                set revoked_at = coalesce(revoked_at, %s),
                    last_used_at = coalesce(last_used_at, %s),
                    updated_at = %s
                where user_id = %s
                  and revoked_at is null
                """,
                (now, now, now, user_id),
            )
        connection.commit()
