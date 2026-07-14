from datetime import UTC, datetime
from typing import Any

from app.db import db_connection
from app.features.shared.platforms import PlatformName
from app.features.targets.schemas import SocialTargetAccountResponse
from app.repositories.platform_repository import require_social_platform


def _has_target_account_column(connection, column_name: str) -> bool:
    with connection.cursor() as cursor:
        cursor.execute(
            """
            select 1
            from information_schema.columns
            where table_name = 'social_target_accounts'
              and column_name = %s
            limit 1
            """,
            (column_name,),
        )
        return cursor.fetchone() is not None


def _target_account_select_sql(
    *,
    include_only_active: bool,
    has_is_active: bool,
    has_comments_enabled: bool,
    has_last_crawled_at: bool,
) -> str:
    is_active_select = "is_active" if has_is_active else "true as is_active"
    comments_enabled_select = (
        "comments_enabled" if has_comments_enabled else "true as comments_enabled"
    )
    last_crawled_select = (
        "last_crawled_at"
        if has_last_crawled_at
        else "null::timestamptz as last_crawled_at"
    )
    active_filter = "and is_active = true" if include_only_active and has_is_active else ""
    return f"""
        select id, platform, label, username, target_url, {is_active_select}, {comments_enabled_select},
               {last_crawled_select}, created_at, updated_at
        from social_target_accounts
        where platform = %s
          {active_filter}
        order by created_at asc
    """


def _row_to_target_account(row: tuple[Any, ...]) -> SocialTargetAccountResponse:
    return SocialTargetAccountResponse(
        id=row[0],
        platform=row[1],
        label=row[2],
        username=row[3],
        target_url=row[4],
        is_active=row[5],
        comments_enabled=row[6],
        last_crawled_at=row[7],
        created_at=row[8],
        updated_at=row[9],
    )


def _normalize_username(username: str) -> str:
    normalized = username.strip().removeprefix("@").strip().strip("/")
    if not normalized:
        raise ValueError("Username target wajib diisi.")
    return normalized


def _build_target_url(platform: PlatformName, username: str) -> str:
    platform_item = require_social_platform(platform)
    return f"{platform_item.base_url.rstrip('/')}/{username}/"


def list_social_target_accounts(
    platform: PlatformName = "instagram",
) -> list[SocialTargetAccountResponse]:
    require_social_platform(platform)
    with db_connection() as connection:
        has_is_active = _has_target_account_column(connection, "is_active")
        has_comments_enabled = _has_target_account_column(connection, "comments_enabled")
        has_last_crawled_at = _has_target_account_column(connection, "last_crawled_at")
        with connection.cursor() as cursor:
            cursor.execute(
                _target_account_select_sql(
                    include_only_active=True,
                    has_is_active=has_is_active,
                    has_comments_enabled=has_comments_enabled,
                    has_last_crawled_at=has_last_crawled_at,
                ),
                (platform,),
            )
            return [_row_to_target_account(row) for row in cursor.fetchall()]


def create_social_target_account(
    label: str,
    username: str,
    platform: PlatformName = "instagram",
) -> SocialTargetAccountResponse:
    timestamp = datetime.now(UTC)
    require_social_platform(platform)
    normalized_username = _normalize_username(username)
    cleaned_label = label.strip() or normalized_username
    target_url = _build_target_url(platform, normalized_username)

    with db_connection() as connection:
        has_is_active = _has_target_account_column(connection, "is_active")
        has_comments_enabled = _has_target_account_column(connection, "comments_enabled")
        has_last_crawled_at = _has_target_account_column(connection, "last_crawled_at")
        is_active_select = "is_active" if has_is_active else "true as is_active"
        comments_enabled_select = (
            "comments_enabled" if has_comments_enabled else "true as comments_enabled"
        )
        last_crawled_select = (
            "last_crawled_at"
            if has_last_crawled_at
            else "null::timestamptz as last_crawled_at"
        )
        with connection.cursor() as cursor:
            cursor.execute(
                f"""
                insert into social_target_accounts (
                    platform, label, username, target_url, comments_enabled, created_at, updated_at
                ) values (%s, %s, %s, %s, %s, %s, %s)
                returning id, platform, label, username, target_url,
                          {is_active_select}, {comments_enabled_select}, {last_crawled_select},
                          created_at, updated_at
                """,
                (
                    platform,
                    cleaned_label,
                    normalized_username,
                    target_url,
                    True,
                    timestamp,
                    timestamp,
                ),
            )
            row = cursor.fetchone()
        connection.commit()

    return _row_to_target_account(row)


def get_social_target_account(
    target_account_id: int,
    platform: PlatformName = "instagram",
) -> SocialTargetAccountResponse | None:
    require_social_platform(platform)
    with db_connection() as connection:
        has_is_active = _has_target_account_column(connection, "is_active")
        has_comments_enabled = _has_target_account_column(connection, "comments_enabled")
        has_last_crawled_at = _has_target_account_column(connection, "last_crawled_at")
        with connection.cursor() as cursor:
            cursor.execute(
                f"""
                select id, platform, label, username, target_url,
                       {"is_active" if has_is_active else "true as is_active"},
                       {"comments_enabled" if has_comments_enabled else "true as comments_enabled"},
                       {"last_crawled_at" if has_last_crawled_at else "null::timestamptz as last_crawled_at"},
                       created_at, updated_at
                from social_target_accounts
                where id = %s and platform = %s
                """,
                (target_account_id, platform),
            )
            row = cursor.fetchone()
    return _row_to_target_account(row) if row else None


def delete_social_target_account(
    target_account_id: int,
    platform: PlatformName = "instagram",
) -> bool:
    require_social_platform(platform)
    with db_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                "delete from social_target_accounts where id = %s and platform = %s",
                (target_account_id, platform),
            )
            deleted = cursor.rowcount > 0
        connection.commit()
    return deleted


def update_target_account_last_crawled_at(
    target_account_id: int,
    *,
    platform: PlatformName = "instagram",
    last_crawled_at: datetime | None = None,
) -> SocialTargetAccountResponse | None:
    require_social_platform(platform)
    timestamp = datetime.now(UTC)
    effective_last_crawled_at = last_crawled_at or timestamp
    has_is_active = True
    has_comments_enabled = True
    has_last_crawled_at = True
    with db_connection() as connection:
        if not _has_target_account_column(connection, "last_crawled_at"):
            return get_social_target_account(target_account_id, platform)
        with connection.cursor() as cursor:
            cursor.execute(
                f"""
                update social_target_accounts
                set last_crawled_at = %s,
                    updated_at = %s
                where id = %s and platform = %s
                returning id, platform, label, username, target_url,
                          {"is_active" if has_is_active else "true as is_active"},
                          {"comments_enabled" if has_comments_enabled else "true as comments_enabled"},
                          {"last_crawled_at" if has_last_crawled_at else "null::timestamptz as last_crawled_at"},
                          created_at, updated_at
                """,
                (effective_last_crawled_at, timestamp, target_account_id, platform),
            )
            row = cursor.fetchone()
        connection.commit()
    return _row_to_target_account(row) if row else None


def update_target_account_comments_enabled(
    target_account_id: int,
    *,
    comments_enabled: bool,
    platform: PlatformName = "instagram",
) -> SocialTargetAccountResponse | None:
    require_social_platform(platform)
    timestamp = datetime.now(UTC)
    with db_connection() as connection:
        if not _has_target_account_column(connection, "comments_enabled"):
            return get_social_target_account(target_account_id, platform)
        has_is_active = _has_target_account_column(connection, "is_active")
        has_last_crawled_at = _has_target_account_column(connection, "last_crawled_at")
        with connection.cursor() as cursor:
            cursor.execute(
                f"""
                update social_target_accounts
                set comments_enabled = %s,
                    updated_at = %s
                where id = %s and platform = %s
                returning id, platform, label, username, target_url,
                          {"is_active" if has_is_active else "true as is_active"},
                          comments_enabled,
                          {"last_crawled_at" if has_last_crawled_at else "null::timestamptz as last_crawled_at"},
                          created_at, updated_at
                """,
                (comments_enabled, timestamp, target_account_id, platform),
            )
            row = cursor.fetchone()
        connection.commit()
    return _row_to_target_account(row) if row else None
