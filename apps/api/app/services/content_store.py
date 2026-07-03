import json
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from app.db import db_connection
from app.schemas.platforms import PlatformName


def _clean(value: Any) -> str:
    return str(value or "").strip()


def _to_int(value: Any) -> int | None:
    text = _clean(value)
    if not text:
        return None
    digits = "".join(ch for ch in text if ch.isdigit())
    return int(digits) if digits else None


def _to_datetime(value: Any) -> datetime | None:
    text = _clean(value)
    if not text:
        return None
    normalized = text.replace("T", " ").replace("Z", "").strip()
    normalized = normalized[:19]
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%d"):
        try:
            return datetime.strptime(normalized, fmt)
        except ValueError:
            continue
    return None


def _content_shortcode_from_url(url: str) -> str | None:
    text = _clean(url).strip("/")
    if not text:
        return None
    parts = text.split("/")
    return parts[-1] if parts else None


def upsert_discovered_posts(
    *,
    platform: PlatformName,
    target_account_id: UUID | None,
    rows: list[dict[str, Any]],
) -> dict[str, int]:
    inserted = 0
    existing = 0
    processed = 0
    now = datetime.now(UTC)

    with db_connection() as connection:
        with connection.cursor() as cursor:
            for row in rows:
                content_url = _clean(row.get("post_url"))
                if not content_url:
                    continue
                processed += 1
                cursor.execute(
                    """
                    select id
                    from social_contents
                    where platform = %s and content_url = %s
                    """,
                    (platform, content_url),
                )
                found = cursor.fetchone()
                if found:
                    existing += 1
                    cursor.execute(
                        """
                        update social_contents
                        set target_account_id = coalesce(%s, target_account_id),
                            content_type = coalesce(nullif(%s, ''), content_type),
                            media_type = coalesce(nullif(%s, ''), media_type),
                            author_username = coalesce(nullif(%s, ''), author_username),
                            media_url = coalesce(nullif(%s, ''), media_url),
                            raw_data = %s::jsonb,
                            last_seen_at = %s,
                            updated_at = %s
                        where platform = %s and content_url = %s
                        """,
                        (
                            target_account_id,
                            _clean(row.get("content_type")),
                            _clean(row.get("media_type")),
                            _clean(row.get("username")),
                            _clean(row.get("media_url")),
                            json.dumps(row),
                            now,
                            now,
                            platform,
                            content_url,
                        ),
                    )
                    continue

                inserted += 1
                cursor.execute(
                    """
                    insert into social_contents (
                        platform, target_account_id, external_id, shortcode, content_url, content_type,
                        media_type, author_username, media_url, raw_data, first_discovered_at,
                        last_seen_at, created_at, updated_at
                    ) values (
                        %s, %s, %s, %s, %s, %s,
                        %s, %s, %s, %s::jsonb, %s,
                        %s, %s, %s
                    )
                    """,
                    (
                        platform,
                        target_account_id,
                        None,
                        _content_shortcode_from_url(content_url),
                        content_url,
                        _clean(row.get("content_type")) or None,
                        _clean(row.get("media_type")) or None,
                        _clean(row.get("username")) or None,
                        _clean(row.get("media_url")) or None,
                        json.dumps(row),
                        now,
                        now,
                        now,
                        now,
                    ),
                )
        connection.commit()

    return {
        "processed": processed,
        "new": inserted,
        "existing": existing,
    }


def upsert_post_details(
    *,
    platform: PlatformName,
    target_account_id: UUID | None,
    row: dict[str, Any],
) -> dict[str, int]:
    content_url = _clean(row.get("post_url"))
    if not content_url:
        return {"processed": 0, "succeeded": 0, "failed": 1}

    now = datetime.now(UTC)
    with db_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                insert into social_contents (
                    platform, target_account_id, external_id, shortcode, content_url, content_type,
                    author_username, caption, like_count, comment_count, share_count, published_at,
                    hashtags, raw_data, first_discovered_at, last_seen_at, created_at, updated_at
                ) values (
                    %s, %s, %s, %s, %s, %s,
                    %s, %s, %s, %s, %s, %s,
                    %s, %s::jsonb, %s, %s, %s, %s
                )
                on conflict (platform, content_url) do update
                set target_account_id = coalesce(excluded.target_account_id, social_contents.target_account_id),
                    content_type = coalesce(excluded.content_type, social_contents.content_type),
                    author_username = coalesce(excluded.author_username, social_contents.author_username),
                    caption = coalesce(excluded.caption, social_contents.caption),
                    like_count = coalesce(excluded.like_count, social_contents.like_count),
                    comment_count = coalesce(excluded.comment_count, social_contents.comment_count),
                    share_count = coalesce(excluded.share_count, social_contents.share_count),
                    published_at = coalesce(excluded.published_at, social_contents.published_at),
                    hashtags = coalesce(excluded.hashtags, social_contents.hashtags),
                    raw_data = excluded.raw_data,
                    last_seen_at = excluded.last_seen_at,
                    updated_at = excluded.updated_at
                """,
                (
                    platform,
                    target_account_id,
                    None,
                    _content_shortcode_from_url(content_url),
                    content_url,
                    _clean(row.get("content_type")) or None,
                    _clean(row.get("username")) or None,
                    _clean(row.get("caption")) or None,
                    _to_int(row.get("likes")),
                    _to_int(row.get("comments")),
                    _to_int(row.get("reposts")),
                    _to_datetime(row.get("posted_at")),
                    _clean(row.get("hashtags")) or None,
                    json.dumps(row),
                    now,
                    now,
                    now,
                    now,
                ),
            )
        connection.commit()

    return {"processed": 1, "succeeded": 1, "failed": 0}


def get_content_id_by_url(platform: PlatformName, content_url: str) -> int | None:
    with db_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                select id
                from social_contents
                where platform = %s and content_url = %s
                """,
                (platform, content_url),
            )
            row = cursor.fetchone()
    return int(row[0]) if row else None


def get_content_comment_count_by_url(platform: PlatformName, content_url: str) -> int | None:
    with db_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                select comment_count
                from social_contents
                where platform = %s and content_url = %s
                """,
                (platform, content_url),
            )
            row = cursor.fetchone()
    return int(row[0]) if row and row[0] is not None else None


def upsert_comments(
    *,
    platform: PlatformName,
    content_id: int,
    rows: list[dict[str, Any]],
    label_map: dict[str, str],
) -> dict[str, int]:
    processed = 0
    inserted = 0
    failed = 0
    now = datetime.now(UTC)

    def field(row: dict[str, Any], *names: str) -> str:
        for name in names:
            for source_path, label in label_map.items():
                if label == name and source_path in row:
                    return _clean(row.get(source_path))
            if name in row:
                return _clean(row.get(name))
        return ""

    with db_connection() as connection:
        with connection.cursor() as cursor:
            for row in rows:
                comment_text = field(row, "comment_text", "content")
                username = field(row, "username")
                if not comment_text and not username:
                    continue
                processed += 1
                comment_url = field(row, "comment_url")
                comment_external_id = field(row, "comment_external_id")
                if not comment_external_id:
                    comment_external_id = comment_url or f"{username}:{comment_text[:80]}"
                try:
                    cursor.execute(
                        """
                        insert into social_comments (
                            platform, content_id, comment_external_id, parent_comment_id, username,
                            username_picture_url, comment_text, like_count, reply_count, commented_at,
                            comment_url, raw_data, created_at, updated_at
                        ) values (
                            %s, %s, %s, %s, %s,
                            %s, %s, %s, %s, %s,
                            %s, %s::jsonb, %s, %s
                        )
                        on conflict (content_id, comment_external_id) do update
                        set parent_comment_id = coalesce(excluded.parent_comment_id, social_comments.parent_comment_id),
                            username = coalesce(excluded.username, social_comments.username),
                            username_picture_url = coalesce(excluded.username_picture_url, social_comments.username_picture_url),
                            comment_text = coalesce(excluded.comment_text, social_comments.comment_text),
                            like_count = coalesce(excluded.like_count, social_comments.like_count),
                            reply_count = coalesce(excluded.reply_count, social_comments.reply_count),
                            commented_at = coalesce(excluded.commented_at, social_comments.commented_at),
                            comment_url = coalesce(excluded.comment_url, social_comments.comment_url),
                            raw_data = excluded.raw_data,
                            updated_at = excluded.updated_at
                        """,
                        (
                            platform,
                            content_id,
                            comment_external_id,
                            field(row, "parent_comment_id"),
                            username or None,
                            field(row, "username_picture_url") or None,
                            comment_text or None,
                            _to_int(field(row, "like_count", "likes")),
                            _to_int(field(row, "reply_count", "replies")),
                            _to_datetime(field(row, "commented_at", "posted_at")),
                            comment_url or None,
                            json.dumps(row),
                            now,
                            now,
                        ),
                    )
                    if cursor.rowcount > 0:
                        inserted += 1
                except Exception:
                    failed += 1
        connection.commit()

    return {
        "processed": processed,
        "collected_comments": inserted,
        "failed": failed,
    }
