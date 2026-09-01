import json
from datetime import UTC, datetime
from typing import Any, cast

from app.db import db_connection
from app.features.shared.platforms import PlatformName
from app.features.targets.schemas import (
    SocialTargetAccountCommentsCrawlMode,
    SocialTargetAccountResponse,
    SocialTargetAccountType,
)
from app.repositories.platform_repository import require_social_platform

COMMENTS_CRAWL_MODE_ALL = "ALL"
COMMENTS_CRAWL_MODE_MIN_COMMENT_COUNT = "MIN_COMMENT_COUNT"
DEFAULT_COMMENTS_CRAWL_MODE = COMMENTS_CRAWL_MODE_MIN_COMMENT_COUNT
DEFAULT_COMMENTS_MIN_COUNT = 500
GEO_CONTEXT_KEYS = ("city", "regency", "province", "country")
COMMENT_CRAWL_DISABLED_REASON = "comment_crawl_disabled"
COMMENT_CRAWL_BELOW_MIN_REASON = "below_min_comment_count"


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


def _normalize_comments_crawl_mode(
    comments_crawl_mode: str | None,
    *,
    default: str,
) -> SocialTargetAccountCommentsCrawlMode:
    normalized = str(comments_crawl_mode or default).strip().upper()
    if normalized not in {COMMENTS_CRAWL_MODE_ALL, COMMENTS_CRAWL_MODE_MIN_COMMENT_COUNT}:
        raise ValueError("Mode crawl comments tidak valid.")
    return cast(SocialTargetAccountCommentsCrawlMode, normalized)


def _normalize_comments_min_count(
    comments_crawl_mode: str,
    comments_min_count: int | None,
) -> int | None:
    if comments_crawl_mode != COMMENTS_CRAWL_MODE_MIN_COMMENT_COUNT:
        return None
    if comments_min_count is None:
        return DEFAULT_COMMENTS_MIN_COUNT
    return max(0, int(comments_min_count))


def _normalize_geo_context(value: object) -> dict[str, str] | None:
    if value is None:
        return None
    if not isinstance(value, dict):
        raise ValueError("geo_context harus berupa object atau null.")

    normalized: dict[str, str] = {}
    for key in GEO_CONTEXT_KEYS:
        raw = value.get(key)
        text = str(raw).strip() if raw is not None else ""
        if text:
            normalized[key] = text[:120]
    return normalized or None


def _geo_context_json(value: object) -> str | None:
    normalized = _normalize_geo_context(value)
    if normalized is None:
        return None
    return json.dumps(normalized, ensure_ascii=False)


def _sync_comment_crawl_statuses_for_target(
    cursor,
    *,
    target_account_id: int,
    platform: PlatformName,
    comments_enabled: bool,
    comments_crawl_mode: str,
    comments_min_count: int | None,
    timestamp: datetime,
) -> None:
    if not comments_enabled:
        cursor.execute(
            """
            update social_contents
            set comment_status = 'SKIPPED',
                comment_status_reason = %s,
                updated_at = %s
            where platform = %s
              and target_account_id = %s
              and last_comment_crawled_at is null
              and coalesce(comment_count, 0) > 0
              and comment_status = any(%s::text[])
            """,
            (
                COMMENT_CRAWL_DISABLED_REASON,
                timestamp,
                platform,
                target_account_id,
                ["WAITING", "PENDING", "SKIPPED"],
            ),
        )
        return

    effective_mode = str(comments_crawl_mode or DEFAULT_COMMENTS_CRAWL_MODE).strip().upper()
    effective_min_count = (
        DEFAULT_COMMENTS_MIN_COUNT
        if comments_min_count is None
        else max(0, int(comments_min_count))
    )
    cursor.execute(
        """
        update social_contents
        set comment_status = 'WAITING',
            comment_status_reason = null,
            updated_at = %s
        where platform = %s
          and target_account_id = %s
          and last_comment_crawled_at is null
          and coalesce(comment_count, 0) > 0
          and comment_status = 'SKIPPED'
          and (
              %s::text <> 'MIN_COMMENT_COUNT'
              or comment_count >= %s::integer
          )
        """,
        (
            timestamp,
            platform,
            target_account_id,
            effective_mode,
            effective_min_count,
        ),
    )
    if effective_mode != COMMENTS_CRAWL_MODE_MIN_COMMENT_COUNT:
        return

    cursor.execute(
        """
        update social_contents
        set comment_status = 'SKIPPED',
            comment_status_reason = %s,
            updated_at = %s
        where platform = %s
          and target_account_id = %s
          and last_comment_crawled_at is null
          and coalesce(comment_count, 0) > 0
          and comment_count < %s::integer
          and comment_status = any(%s::text[])
        """,
        (
            COMMENT_CRAWL_BELOW_MIN_REASON,
            timestamp,
            platform,
            target_account_id,
            effective_min_count,
            ["WAITING", "PENDING", "SKIPPED"],
        ),
    )


def _target_account_select_sql(
    *,
    include_only_active: bool,
    has_is_active: bool,
    has_comments_enabled: bool,
    has_comments_crawl_mode: bool,
    has_comments_min_count: bool,
    has_last_crawled_at: bool,
    has_account_type: bool,
    has_profile_picture_url: bool,
    has_post_count: bool,
    has_follower_count: bool,
    has_following_count: bool,
    has_profile_description: bool,
    has_geo_context: bool,
) -> str:
    is_active_select = "is_active" if has_is_active else "true as is_active"
    comments_enabled_select = (
        "comments_enabled" if has_comments_enabled else "true as comments_enabled"
    )
    comments_crawl_mode_select = (
        "comments_crawl_mode"
        if has_comments_crawl_mode
        else "'ALL'::text as comments_crawl_mode"
    )
    comments_min_count_select = (
        "comments_min_count"
        if has_comments_min_count
        else "null::integer as comments_min_count"
    )
    last_crawled_select = (
        "last_crawled_at"
        if has_last_crawled_at
        else "null::timestamptz as last_crawled_at"
    )
    account_type_select = (
        "account_type" if has_account_type else "null::text as account_type"
    )
    profile_picture_url_select = (
        "profile_picture_url"
        if has_profile_picture_url
        else "null::text as profile_picture_url"
    )
    post_count_select = "post_count" if has_post_count else "null::integer as post_count"
    follower_count_select = (
        "follower_count" if has_follower_count else "null::integer as follower_count"
    )
    following_count_select = (
        "following_count" if has_following_count else "null::integer as following_count"
    )
    profile_description_select = (
        "profile_description"
        if has_profile_description
        else "null::text as profile_description"
    )
    geo_context_select = (
        "geo_context" if has_geo_context else "null::jsonb as geo_context"
    )
    active_filter = "and is_active = true" if include_only_active and has_is_active else ""
    return f"""
        select id, platform, label, username, {account_type_select}, target_url,
               {is_active_select}, {comments_enabled_select}, {comments_crawl_mode_select},
               {comments_min_count_select}, {last_crawled_select},
               {profile_picture_url_select}, {post_count_select}, {follower_count_select},
               {following_count_select}, {profile_description_select}, {geo_context_select},
               created_at, updated_at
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
        account_type=row[4],
        geo_context=_normalize_geo_context(row[16]),
        target_url=row[5],
        is_active=row[6],
        comments_enabled=row[7],
        comments_crawl_mode=row[8] or COMMENTS_CRAWL_MODE_ALL,
        comments_min_count=row[9],
        last_crawled_at=row[10],
        profile_picture_url=row[11],
        post_count=row[12],
        follower_count=row[13],
        following_count=row[14],
        profile_description=row[15],
        created_at=row[17],
        updated_at=row[18],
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
    *,
    include_only_active: bool = True,
) -> list[SocialTargetAccountResponse]:
    require_social_platform(platform)
    with db_connection() as connection:
        has_is_active = _has_target_account_column(connection, "is_active")
        has_comments_enabled = _has_target_account_column(connection, "comments_enabled")
        has_comments_crawl_mode = _has_target_account_column(connection, "comments_crawl_mode")
        has_comments_min_count = _has_target_account_column(connection, "comments_min_count")
        has_last_crawled_at = _has_target_account_column(connection, "last_crawled_at")
        has_account_type = _has_target_account_column(connection, "account_type")
        has_profile_picture_url = _has_target_account_column(connection, "profile_picture_url")
        has_post_count = _has_target_account_column(connection, "post_count")
        has_follower_count = _has_target_account_column(connection, "follower_count")
        has_following_count = _has_target_account_column(connection, "following_count")
        has_profile_description = _has_target_account_column(connection, "profile_description")
        has_geo_context = _has_target_account_column(connection, "geo_context")
        with connection.cursor() as cursor:
            cursor.execute(
                _target_account_select_sql(
                    include_only_active=include_only_active,
                    has_is_active=has_is_active,
                    has_comments_enabled=has_comments_enabled,
                    has_comments_crawl_mode=has_comments_crawl_mode,
                    has_comments_min_count=has_comments_min_count,
                    has_last_crawled_at=has_last_crawled_at,
                    has_account_type=has_account_type,
                    has_profile_picture_url=has_profile_picture_url,
                    has_post_count=has_post_count,
                    has_follower_count=has_follower_count,
                    has_following_count=has_following_count,
                    has_profile_description=has_profile_description,
                    has_geo_context=has_geo_context,
                ),
                (platform,),
            )
            return [_row_to_target_account(row) for row in cursor.fetchall()]


def create_social_target_account(
    label: str,
    username: str,
    account_type: SocialTargetAccountType,
    platform: PlatformName = "instagram",
    *,
    geo_context: dict[str, str] | None = None,
    comments_enabled: bool = True,
    comments_crawl_mode: SocialTargetAccountCommentsCrawlMode | None = None,
    comments_min_count: int | None = None,
) -> SocialTargetAccountResponse:
    timestamp = datetime.now(UTC)
    require_social_platform(platform)
    normalized_username = _normalize_username(username)
    cleaned_label = label.strip() or normalized_username
    target_url = _build_target_url(platform, normalized_username)
    effective_comments_crawl_mode = _normalize_comments_crawl_mode(
        comments_crawl_mode,
        default=DEFAULT_COMMENTS_CRAWL_MODE,
    )
    effective_comments_min_count = _normalize_comments_min_count(
        effective_comments_crawl_mode,
        comments_min_count,
    )
    effective_geo_context = _normalize_geo_context(geo_context)

    with db_connection() as connection:
        has_is_active = _has_target_account_column(connection, "is_active")
        has_comments_enabled = _has_target_account_column(connection, "comments_enabled")
        has_comments_crawl_mode = _has_target_account_column(connection, "comments_crawl_mode")
        has_comments_min_count = _has_target_account_column(connection, "comments_min_count")
        has_last_crawled_at = _has_target_account_column(connection, "last_crawled_at")
        has_account_type = _has_target_account_column(connection, "account_type")
        has_profile_picture_url = _has_target_account_column(connection, "profile_picture_url")
        has_post_count = _has_target_account_column(connection, "post_count")
        has_follower_count = _has_target_account_column(connection, "follower_count")
        has_following_count = _has_target_account_column(connection, "following_count")
        has_profile_description = _has_target_account_column(connection, "profile_description")
        has_geo_context = _has_target_account_column(connection, "geo_context")
        is_active_select = "is_active" if has_is_active else "true as is_active"
        comments_enabled_select = (
            "comments_enabled" if has_comments_enabled else "true as comments_enabled"
        )
        comments_crawl_mode_select = (
            "comments_crawl_mode"
            if has_comments_crawl_mode
            else "'ALL'::text as comments_crawl_mode"
        )
        comments_min_count_select = (
            "comments_min_count"
            if has_comments_min_count
            else "null::integer as comments_min_count"
        )
        last_crawled_select = (
            "last_crawled_at"
            if has_last_crawled_at
            else "null::timestamptz as last_crawled_at"
        )
        account_type_select = (
            "account_type" if has_account_type else "null::text as account_type"
        )
        geo_context_select = (
            "geo_context" if has_geo_context else "null::jsonb as geo_context"
        )
        insert_columns = ["platform", "label", "username"]
        insert_values: list[Any] = [platform, cleaned_label, normalized_username]
        insert_placeholders = ["%s", "%s", "%s"]
        if has_account_type:
            insert_columns.append("account_type")
            insert_values.append(account_type)
            insert_placeholders.append("%s")
        insert_columns.extend(["target_url", "comments_enabled"])
        insert_values.extend([target_url, comments_enabled])
        insert_placeholders.extend(["%s", "%s"])
        if has_comments_crawl_mode:
            insert_columns.append("comments_crawl_mode")
            insert_values.append(effective_comments_crawl_mode)
            insert_placeholders.append("%s")
        if has_comments_min_count:
            insert_columns.append("comments_min_count")
            insert_values.append(effective_comments_min_count)
            insert_placeholders.append("%s")
        if has_geo_context:
            insert_columns.append("geo_context")
            insert_values.append(_geo_context_json(effective_geo_context))
            insert_placeholders.append("%s::jsonb")
        insert_columns.extend(["created_at", "updated_at"])
        insert_values.extend([timestamp, timestamp])
        insert_placeholders.extend(["%s", "%s"])
        with connection.cursor() as cursor:
            cursor.execute(
                f"""
                insert into social_target_accounts (
                    {", ".join(insert_columns)}
                ) values ({", ".join(insert_placeholders)})
                returning id, platform, label, username, {account_type_select}, target_url,
                          {is_active_select}, {comments_enabled_select}, {comments_crawl_mode_select},
                          {comments_min_count_select}, {last_crawled_select},
                          {"profile_picture_url" if has_profile_picture_url else "null::text as profile_picture_url"},
                          {"post_count" if has_post_count else "null::integer as post_count"},
                          {"follower_count" if has_follower_count else "null::integer as follower_count"},
                          {"following_count" if has_following_count else "null::integer as following_count"},
                          {"profile_description" if has_profile_description else "null::text as profile_description"},
                          {geo_context_select},
                          created_at, updated_at
                """,
                tuple(insert_values),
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
        has_comments_crawl_mode = _has_target_account_column(connection, "comments_crawl_mode")
        has_comments_min_count = _has_target_account_column(connection, "comments_min_count")
        has_last_crawled_at = _has_target_account_column(connection, "last_crawled_at")
        has_account_type = _has_target_account_column(connection, "account_type")
        has_profile_picture_url = _has_target_account_column(connection, "profile_picture_url")
        has_post_count = _has_target_account_column(connection, "post_count")
        has_follower_count = _has_target_account_column(connection, "follower_count")
        has_following_count = _has_target_account_column(connection, "following_count")
        has_profile_description = _has_target_account_column(connection, "profile_description")
        has_geo_context = _has_target_account_column(connection, "geo_context")
        with connection.cursor() as cursor:
            cursor.execute(
                f"""
                select id, platform, label, username,
                       {"account_type" if has_account_type else "null::text as account_type"},
                       target_url,
                       {"is_active" if has_is_active else "true as is_active"},
                       {"comments_enabled" if has_comments_enabled else "true as comments_enabled"},
                       {"comments_crawl_mode" if has_comments_crawl_mode else "'ALL'::text as comments_crawl_mode"},
                       {"comments_min_count" if has_comments_min_count else "null::integer as comments_min_count"},
                       {"last_crawled_at" if has_last_crawled_at else "null::timestamptz as last_crawled_at"},
                       {"profile_picture_url" if has_profile_picture_url else "null::text as profile_picture_url"},
                       {"post_count" if has_post_count else "null::integer as post_count"},
                       {"follower_count" if has_follower_count else "null::integer as follower_count"},
                       {"following_count" if has_following_count else "null::integer as following_count"},
                       {"profile_description" if has_profile_description else "null::text as profile_description"},
                       {"geo_context" if has_geo_context else "null::jsonb as geo_context"},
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
    with db_connection() as connection:
        has_last_crawled_at = _has_target_account_column(connection, "last_crawled_at")
        if not has_last_crawled_at:
            return get_social_target_account(target_account_id, platform)
        has_is_active = _has_target_account_column(connection, "is_active")
        has_comments_enabled = _has_target_account_column(connection, "comments_enabled")
        has_comments_crawl_mode = _has_target_account_column(connection, "comments_crawl_mode")
        has_comments_min_count = _has_target_account_column(connection, "comments_min_count")
        has_account_type = _has_target_account_column(connection, "account_type")
        has_profile_picture_url = _has_target_account_column(connection, "profile_picture_url")
        has_post_count = _has_target_account_column(connection, "post_count")
        has_follower_count = _has_target_account_column(connection, "follower_count")
        has_following_count = _has_target_account_column(connection, "following_count")
        has_profile_description = _has_target_account_column(connection, "profile_description")
        has_geo_context = _has_target_account_column(connection, "geo_context")
        with connection.cursor() as cursor:
            cursor.execute(
                f"""
                update social_target_accounts
                set last_crawled_at = %s,
                    updated_at = %s
                where id = %s and platform = %s
                returning id, platform, label, username,
                          {"account_type" if has_account_type else "null::text as account_type"}, target_url,
                          {"is_active" if has_is_active else "true as is_active"},
                          {"comments_enabled" if has_comments_enabled else "true as comments_enabled"},
                          {"comments_crawl_mode" if has_comments_crawl_mode else "'ALL'::text as comments_crawl_mode"},
                          {"comments_min_count" if has_comments_min_count else "null::integer as comments_min_count"},
                          {"last_crawled_at" if has_last_crawled_at else "null::timestamptz as last_crawled_at"},
                          {"profile_picture_url" if has_profile_picture_url else "null::text as profile_picture_url"},
                          {"post_count" if has_post_count else "null::integer as post_count"},
                          {"follower_count" if has_follower_count else "null::integer as follower_count"},
                          {"following_count" if has_following_count else "null::integer as following_count"},
                          {"profile_description" if has_profile_description else "null::text as profile_description"},
                          {"geo_context" if has_geo_context else "null::jsonb as geo_context"},
                          created_at, updated_at
                """,
                (effective_last_crawled_at, timestamp, target_account_id, platform),
            )
            row = cursor.fetchone()
        connection.commit()
    return _row_to_target_account(row) if row else None


def update_social_target_account(
    target_account_id: int,
    *,
    label: str | None = None,
    username: str | None = None,
    is_active: bool | None = None,
    comments_enabled: bool | None = None,
    comments_crawl_mode: SocialTargetAccountCommentsCrawlMode | None = None,
    comments_min_count: int | None = None,
    account_type: SocialTargetAccountType | None = None,
    geo_context: dict[str, str] | None = None,
    geo_context_is_set: bool = False,
    platform: PlatformName = "instagram",
) -> SocialTargetAccountResponse | None:
    require_social_platform(platform)
    timestamp = datetime.now(UTC)
    normalized_username = _normalize_username(username) if username is not None else None
    effective_comments_crawl_mode = (
        _normalize_comments_crawl_mode(
            comments_crawl_mode,
            default=COMMENTS_CRAWL_MODE_ALL,
        )
        if comments_crawl_mode is not None
        else None
    )
    effective_comments_min_count = (
        _normalize_comments_min_count(effective_comments_crawl_mode, comments_min_count)
        if effective_comments_crawl_mode is not None
        else (max(0, int(comments_min_count)) if comments_min_count is not None else None)
    )
    effective_geo_context = _normalize_geo_context(geo_context) if geo_context_is_set else None
    with db_connection() as connection:
        has_is_active = _has_target_account_column(connection, "is_active")
        has_comments_enabled = _has_target_account_column(connection, "comments_enabled")
        has_comments_crawl_mode = _has_target_account_column(connection, "comments_crawl_mode")
        has_comments_min_count = _has_target_account_column(connection, "comments_min_count")
        has_last_crawled_at = _has_target_account_column(connection, "last_crawled_at")
        has_account_type = _has_target_account_column(connection, "account_type")
        has_profile_picture_url = _has_target_account_column(connection, "profile_picture_url")
        has_post_count = _has_target_account_column(connection, "post_count")
        has_follower_count = _has_target_account_column(connection, "follower_count")
        has_following_count = _has_target_account_column(connection, "following_count")
        has_profile_description = _has_target_account_column(connection, "profile_description")
        has_geo_context = _has_target_account_column(connection, "geo_context")
        if (
            (is_active is not None and not has_is_active)
            or (comments_enabled is not None and not has_comments_enabled)
            or (comments_crawl_mode is not None and not has_comments_crawl_mode)
            or (comments_min_count is not None and not has_comments_min_count)
            or (geo_context_is_set and not has_geo_context)
        ):
            return get_social_target_account(target_account_id, platform)
        next_target_url = (
            _build_target_url(platform, normalized_username)
            if normalized_username is not None
            else None
        )
        update_clauses = [
            "label = coalesce(%s, label)",
            "username = coalesce(%s, username)",
            "target_url = coalesce(%s, target_url)",
            "updated_at = %s",
        ]
        params: list[Any] = [
            label.strip() if label is not None else None,
            normalized_username,
            next_target_url,
            timestamp,
        ]
        if has_account_type:
            update_clauses.insert(2, "account_type = coalesce(%s, account_type)")
            params.insert(2, account_type)
        if has_is_active:
            update_clauses.insert(-1, "is_active = coalesce(%s, is_active)")
            params.insert(-1, is_active)
        if has_comments_enabled:
            update_clauses.insert(-1, "comments_enabled = coalesce(%s, comments_enabled)")
            params.insert(-1, comments_enabled)
        if has_comments_crawl_mode:
            update_clauses.insert(-1, "comments_crawl_mode = coalesce(%s, comments_crawl_mode)")
            params.insert(-1, effective_comments_crawl_mode)
        if has_comments_min_count and effective_comments_crawl_mode == COMMENTS_CRAWL_MODE_ALL:
            update_clauses.insert(-1, "comments_min_count = null")
        elif has_comments_min_count and effective_comments_min_count is not None:
            update_clauses.insert(-1, "comments_min_count = %s")
            params.insert(-1, effective_comments_min_count)
        if has_geo_context and geo_context_is_set:
            update_clauses.insert(-1, "geo_context = %s::jsonb")
            params.insert(-1, _geo_context_json(effective_geo_context))
        with connection.cursor() as cursor:
            cursor.execute(
                f"""
                update social_target_accounts
                set {", ".join(update_clauses)}
                where id = %s and platform = %s
                returning id, platform, label, username,
                          {"account_type" if has_account_type else "null::text as account_type"},
                          target_url,
                          {"is_active" if has_is_active else "true as is_active"},
                          {"comments_enabled" if has_comments_enabled else "true as comments_enabled"},
                          {"comments_crawl_mode" if has_comments_crawl_mode else "'ALL'::text as comments_crawl_mode"},
                          {"comments_min_count" if has_comments_min_count else "null::integer as comments_min_count"},
                          {"last_crawled_at" if has_last_crawled_at else "null::timestamptz as last_crawled_at"},
                          {"profile_picture_url" if has_profile_picture_url else "null::text as profile_picture_url"},
                          {"post_count" if has_post_count else "null::integer as post_count"},
                          {"follower_count" if has_follower_count else "null::integer as follower_count"},
                          {"following_count" if has_following_count else "null::integer as following_count"},
                          {"profile_description" if has_profile_description else "null::text as profile_description"},
                          {"geo_context" if has_geo_context else "null::jsonb as geo_context"},
                          created_at, updated_at
                """,
                tuple([*params, target_account_id, platform]),
            )
            row = cursor.fetchone()
            if row and (
                comments_enabled is not None
                or comments_crawl_mode is not None
                or comments_min_count is not None
            ):
                _sync_comment_crawl_statuses_for_target(
                    cursor,
                    target_account_id=target_account_id,
                    platform=platform,
                    comments_enabled=bool(row[7]),
                    comments_crawl_mode=row[8],
                    comments_min_count=row[9],
                    timestamp=timestamp,
                )
        connection.commit()
    return _row_to_target_account(row) if row else None


def update_social_target_account_profile(
    target_account_id: int,
    *,
    profile_picture_url: str | None = None,
    post_count: int | None = None,
    follower_count: int | None = None,
    following_count: int | None = None,
    profile_description: str | None = None,
    platform: PlatformName = "instagram",
) -> SocialTargetAccountResponse | None:
    require_social_platform(platform)
    timestamp = datetime.now(UTC)
    with db_connection() as connection:
        has_is_active = _has_target_account_column(connection, "is_active")
        has_comments_enabled = _has_target_account_column(connection, "comments_enabled")
        has_comments_crawl_mode = _has_target_account_column(connection, "comments_crawl_mode")
        has_comments_min_count = _has_target_account_column(connection, "comments_min_count")
        has_last_crawled_at = _has_target_account_column(connection, "last_crawled_at")
        has_account_type = _has_target_account_column(connection, "account_type")
        has_profile_picture_url = _has_target_account_column(connection, "profile_picture_url")
        has_post_count = _has_target_account_column(connection, "post_count")
        has_follower_count = _has_target_account_column(connection, "follower_count")
        has_following_count = _has_target_account_column(connection, "following_count")
        has_profile_description = _has_target_account_column(connection, "profile_description")
        has_geo_context = _has_target_account_column(connection, "geo_context")

        update_clauses = ["updated_at = %s"]
        params: list[Any] = [timestamp]
        if has_profile_picture_url:
            update_clauses.insert(0, "profile_picture_url = coalesce(%s, profile_picture_url)")
            params.insert(0, profile_picture_url.strip() if profile_picture_url else None)
        if has_post_count:
            update_clauses.insert(0, "post_count = coalesce(%s, post_count)")
            params.insert(0, post_count)
        if has_follower_count:
            update_clauses.insert(0, "follower_count = coalesce(%s, follower_count)")
            params.insert(0, follower_count)
        if has_following_count:
            update_clauses.insert(0, "following_count = coalesce(%s, following_count)")
            params.insert(0, following_count)
        if has_profile_description:
            update_clauses.insert(0, "profile_description = coalesce(%s, profile_description)")
            params.insert(0, profile_description.strip() if profile_description else None)

        with connection.cursor() as cursor:
            cursor.execute(
                f"""
                update social_target_accounts
                set {", ".join(update_clauses)}
                where id = %s and platform = %s
                returning id, platform, label, username,
                          {"account_type" if has_account_type else "null::text as account_type"},
                          target_url,
                          {"is_active" if has_is_active else "true as is_active"},
                          {"comments_enabled" if has_comments_enabled else "true as comments_enabled"},
                          {"comments_crawl_mode" if has_comments_crawl_mode else "'ALL'::text as comments_crawl_mode"},
                          {"comments_min_count" if has_comments_min_count else "null::integer as comments_min_count"},
                          {"last_crawled_at" if has_last_crawled_at else "null::timestamptz as last_crawled_at"},
                          {"profile_picture_url" if has_profile_picture_url else "null::text as profile_picture_url"},
                          {"post_count" if has_post_count else "null::integer as post_count"},
                          {"follower_count" if has_follower_count else "null::integer as follower_count"},
                          {"following_count" if has_following_count else "null::integer as following_count"},
                          {"profile_description" if has_profile_description else "null::text as profile_description"},
                          {"geo_context" if has_geo_context else "null::jsonb as geo_context"},
                          created_at, updated_at
                """,
                tuple([*params, target_account_id, platform]),
            )
            row = cursor.fetchone()
        connection.commit()
    return _row_to_target_account(row) if row else None
