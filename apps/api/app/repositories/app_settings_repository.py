from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from app.config import settings
from app.db import db_connection

CONTENT_MATURE_HOURS_KEY = "content_mature_hours"
MIN_CONTENT_MATURE_HOURS = 1
MAX_CONTENT_MATURE_HOURS = 24


def normalize_content_mature_hours(value: Any) -> int:
    try:
        hours = int(value)
    except (TypeError, ValueError) as exc:
        raise ValueError("content_mature_hours harus berupa angka.") from exc
    if not MIN_CONTENT_MATURE_HOURS <= hours <= MAX_CONTENT_MATURE_HOURS:
        raise ValueError("content_mature_hours harus berada di rentang 1 sampai 24.")
    return hours


def default_content_mature_hours() -> int:
    return normalize_content_mature_hours(settings.content_mature_hours)


def _row_value_to_content_mature_hours(value: Any) -> int:
    if value is None or str(value).strip() == "":
        return default_content_mature_hours()
    return normalize_content_mature_hours(value)


def get_content_mature_hours(cursor=None) -> int:
    if cursor is not None:
        cursor.execute(
            """
            select value
            from app_settings
            where key = %s
            """,
            (CONTENT_MATURE_HOURS_KEY,),
        )
        row = cursor.fetchone()
        return _row_value_to_content_mature_hours(row[0] if row else None)

    with db_connection() as connection:
        with connection.cursor() as read_cursor:
            return get_content_mature_hours(read_cursor)


def get_admin_settings() -> dict[str, int]:
    return {"content_mature_hours": get_content_mature_hours()}


def update_content_mature_hours(value: int) -> dict[str, int]:
    hours = normalize_content_mature_hours(value)
    now = datetime.now(UTC)
    with db_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                insert into app_settings (key, value, created_at, updated_at)
                values (%s, %s, %s, %s)
                on conflict (key) do update
                set value = excluded.value,
                    updated_at = excluded.updated_at
                """,
                (CONTENT_MATURE_HOURS_KEY, str(hours), now, now),
            )
        connection.commit()
    return {"content_mature_hours": hours}
