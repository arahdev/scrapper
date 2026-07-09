from __future__ import annotations

from datetime import datetime
from typing import Any

from app.db import db_connection


def get_login_throttle(scope: str, identifier: str) -> dict[str, Any] | None:
    with db_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                select scope, identifier, failure_count, last_failed_at,
                       locked_until, created_at, updated_at
                from app_auth_login_throttles
                where scope = %s and identifier = %s
                """,
                (scope, identifier),
            )
            row = cursor.fetchone()
    if not row:
        return None
    return {
        "scope": row[0],
        "identifier": row[1],
        "failure_count": row[2],
        "last_failed_at": row[3],
        "locked_until": row[4],
        "created_at": row[5],
        "updated_at": row[6],
    }


def upsert_login_throttle(
    *,
    scope: str,
    identifier: str,
    failure_count: int,
    last_failed_at: datetime,
    locked_until: datetime | None,
) -> None:
    with db_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                insert into app_auth_login_throttles (
                    scope, identifier, failure_count, last_failed_at, locked_until, created_at, updated_at
                ) values (%s, %s, %s, %s, %s, now(), now())
                on conflict (scope, identifier)
                do update set
                    failure_count = excluded.failure_count,
                    last_failed_at = excluded.last_failed_at,
                    locked_until = excluded.locked_until,
                    updated_at = now()
                """,
                (scope, identifier, failure_count, last_failed_at, locked_until),
            )
        connection.commit()


def clear_login_throttle(scope: str, identifier: str) -> None:
    with db_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                delete from app_auth_login_throttles
                where scope = %s and identifier = %s
                """,
                (scope, identifier),
            )
        connection.commit()
