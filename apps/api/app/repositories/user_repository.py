from __future__ import annotations

from datetime import UTC, datetime
from typing import Any
from uuid import UUID, uuid4

from app.db import db_connection
from app.features.auth.schemas import AuthUserResponse


def _row_to_user(row: tuple[Any, ...]) -> AuthUserResponse:
    return AuthUserResponse(
        id=row[0],
        email=row[1],
        display_name=row[2],
        role=row[3],
        is_active=row[4],
        last_login_at=row[5],
        created_at=row[6],
        updated_at=row[7],
    )


def count_users() -> int:
    with db_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute("select count(*) from app_users")
            row = cursor.fetchone()
    return int(row[0]) if row else 0


def count_active_users_by_role(role: str) -> int:
    with db_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                "select count(*) from app_users where role = %s and is_active = true",
                (role,),
            )
            row = cursor.fetchone()
    return int(row[0]) if row else 0


def create_user(
    *,
    email: str,
    password_hash: str,
    display_name: str | None,
    role: str = "admin",
) -> AuthUserResponse:
    user_id = uuid4()
    timestamp = datetime.now(UTC)
    with db_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                insert into app_users (
                    id, email, password_hash, display_name, role, is_active,
                    last_login_at, created_at, updated_at
                ) values (%s, %s, %s, %s, %s, true, null, %s, %s)
                returning id, email, display_name, role, is_active,
                          last_login_at, created_at, updated_at
                """,
                (
                    user_id,
                    email,
                    password_hash,
                    display_name,
                    role,
                    timestamp,
                    timestamp,
                ),
            )
            row = cursor.fetchone()
        connection.commit()
    return _row_to_user(row)


def get_user_by_email(email: str) -> tuple[AuthUserResponse, str] | None:
    with db_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                select id, email, display_name, role, is_active,
                       last_login_at, created_at, updated_at, password_hash
                from app_users
                where email = %s
                """,
                (email,),
            )
            row = cursor.fetchone()
    if not row:
        return None
    return _row_to_user(row[:8]), row[8]


def get_user_by_id(user_id: UUID) -> AuthUserResponse | None:
    with db_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                select id, email, display_name, role, is_active,
                       last_login_at, created_at, updated_at
                from app_users
                where id = %s
                """,
                (user_id,),
            )
            row = cursor.fetchone()
    return _row_to_user(row) if row else None


def list_users() -> list[AuthUserResponse]:
    with db_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                select id, email, display_name, role, is_active,
                       last_login_at, created_at, updated_at
                from app_users
                order by created_at asc, email asc
                """
            )
            rows = cursor.fetchall()
    return [_row_to_user(row) for row in rows]


def set_user_active(user_id: UUID, is_active: bool) -> AuthUserResponse | None:
    timestamp = datetime.now(UTC)
    with db_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                update app_users
                set is_active = %s,
                    updated_at = %s
                where id = %s
                returning id, email, display_name, role, is_active,
                          last_login_at, created_at, updated_at
                """,
                (is_active, timestamp, user_id),
            )
            row = cursor.fetchone()
        connection.commit()
    return _row_to_user(row) if row else None


def update_last_login_at(user_id: UUID) -> AuthUserResponse | None:
    timestamp = datetime.now(UTC)
    with db_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                update app_users
                set last_login_at = %s,
                    updated_at = %s
                where id = %s
                returning id, email, display_name, role, is_active,
                          last_login_at, created_at, updated_at
                """,
                (timestamp, timestamp, user_id),
            )
            row = cursor.fetchone()
        connection.commit()
    return _row_to_user(row) if row else None
