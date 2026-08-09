from __future__ import annotations

from datetime import UTC, datetime
from typing import Any
from uuid import UUID, uuid4

from app.db import db_connection
from app.features.auth.schemas import AuthUserResponse

USER_SELECT_COLUMNS = """
id, email, display_name, role, is_active, last_login_at, created_at, updated_at,
google_sub, picture_url
"""


def _row_to_user(row: tuple[Any, ...]) -> AuthUserResponse:
    display_name = row[2]
    is_active = bool(row[4])
    return AuthUserResponse(
        id=row[0],
        google_sub=row[8] if len(row) > 8 else None,
        email=row[1],
        name=display_name,
        display_name=display_name,
        picture_url=row[9] if len(row) > 9 else None,
        role=row[3],
        status="ACTIVE" if is_active else "INACTIVE",
        is_active=is_active,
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
    password_hash: str | None,
    display_name: str | None,
    role: str = "admin",
    google_sub: str | None = None,
    picture_url: str | None = None,
) -> AuthUserResponse:
    user_id = uuid4()
    timestamp = datetime.now(UTC)
    with db_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                insert into app_users (
                    id, email, password_hash, display_name, role, is_active,
                    google_sub, picture_url,
                    last_login_at, created_at, updated_at
                ) values (%s, %s, %s, %s, %s, true, %s, %s, null, %s, %s)
                returning id, email, display_name, role, is_active,
                          last_login_at, created_at, updated_at, google_sub, picture_url
                """,
                (
                    user_id,
                    email,
                    password_hash,
                    display_name,
                    role,
                    google_sub,
                    picture_url,
                    timestamp,
                    timestamp,
                ),
            )
            row = cursor.fetchone()
        connection.commit()
    return _row_to_user(row)


def get_user_by_email(email: str) -> tuple[AuthUserResponse, str | None] | None:
    with db_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                select id, email, display_name, role, is_active,
                       last_login_at, created_at, updated_at, google_sub, picture_url,
                       password_hash
                from app_users
                where email = %s
                """,
                (email,),
            )
            row = cursor.fetchone()
    if not row:
        return None
    return _row_to_user(row[:10]), row[10]


def get_user_by_google_sub(google_sub: str) -> AuthUserResponse | None:
    with db_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                f"""
                select {USER_SELECT_COLUMNS}
                from app_users
                where google_sub = %s
                """,
                (google_sub,),
            )
            row = cursor.fetchone()
    return _row_to_user(row) if row else None


def get_user_by_id(user_id: UUID) -> AuthUserResponse | None:
    with db_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                f"""
                select {USER_SELECT_COLUMNS}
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
                f"""
                select {USER_SELECT_COLUMNS}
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
                          last_login_at, created_at, updated_at, google_sub, picture_url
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
                          last_login_at, created_at, updated_at, google_sub, picture_url
                """,
                (timestamp, timestamp, user_id),
            )
            row = cursor.fetchone()
        connection.commit()
    return _row_to_user(row) if row else None


def upsert_google_user(
    *,
    google_sub: str,
    email: str,
    display_name: str | None,
    picture_url: str | None,
) -> AuthUserResponse:
    timestamp = datetime.now(UTC)
    existing = get_user_by_google_sub(google_sub)
    if existing is not None:
        with db_connection() as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    """
                    update app_users
                    set email = %s,
                        display_name = coalesce(%s, display_name),
                        picture_url = coalesce(%s, picture_url),
                        last_login_at = %s,
                        updated_at = %s
                    where id = %s
                    returning id, email, display_name, role, is_active,
                              last_login_at, created_at, updated_at, google_sub, picture_url
                    """,
                    (email, display_name, picture_url, timestamp, timestamp, existing.id),
                )
                row = cursor.fetchone()
            connection.commit()
        return _row_to_user(row)

    email_record = get_user_by_email(email)
    if email_record is not None:
        user, _ = email_record
        with db_connection() as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    """
                    update app_users
                    set google_sub = %s,
                        display_name = coalesce(%s, display_name),
                        picture_url = coalesce(%s, picture_url),
                        last_login_at = %s,
                        updated_at = %s
                    where id = %s
                    returning id, email, display_name, role, is_active,
                              last_login_at, created_at, updated_at, google_sub, picture_url
                    """,
                    (google_sub, display_name, picture_url, timestamp, timestamp, user.id),
                )
                row = cursor.fetchone()
            connection.commit()
        return _row_to_user(row)

    user = create_user(
        email=email,
        password_hash=None,
        display_name=display_name,
        role="user",
        google_sub=google_sub,
        picture_url=picture_url,
    )
    return update_last_login_at(user.id) or user
