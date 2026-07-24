from __future__ import annotations

from typing import Any

from app.db import db_connection
from app.features.shared.platforms import SocialPlatformResponse


def _row_to_platform(row: tuple[Any, ...]) -> SocialPlatformResponse:
    return SocialPlatformResponse(
        name=row[0],
        display_name=row[1],
        platform_code=row[2],
        base_url=row[3],
        worker_url=row[4],
        is_active=row[5],
        created_at=row[6],
        updated_at=row[7],
    )


def list_social_platforms(*, active_only: bool = True) -> list[SocialPlatformResponse]:
    with db_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                select name, display_name, platform_code, base_url, worker_url, is_active, created_at, updated_at
                from social_platforms
                where (%s = false or is_active = true)
                order by display_name asc, name asc
                """,
                (active_only,),
            )
            return [_row_to_platform(row) for row in cursor.fetchall()]


def get_social_platform(platform: str) -> SocialPlatformResponse | None:
    with db_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                select name, display_name, platform_code, base_url, worker_url, is_active, created_at, updated_at
                from social_platforms
                where name = %s
                """,
                (platform,),
            )
            row = cursor.fetchone()
    return _row_to_platform(row) if row else None


def require_social_platform(platform: str, *, active_only: bool = True) -> SocialPlatformResponse:
    item = get_social_platform(platform)
    if item is None:
        raise ValueError(f"Platform `{platform}` tidak terdaftar.")
    if active_only and not item.is_active:
        raise ValueError(f"Platform `{platform}` sedang nonaktif.")
    return item
