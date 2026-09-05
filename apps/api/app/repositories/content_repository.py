from datetime import UTC, datetime, timedelta
from typing import Any
from urllib.parse import urljoin

from app.db import db_connection
from app.features.shared.platforms import PlatformName
from app.services.content.schedule import (
    calculate_mature_at as _calculate_mature_at,
    calculate_maturity_status as _calculate_maturity_status,
    calculate_next_comment_crawl_at as _calculate_next_comment_crawl_at,
    schedule_next_comment_crawl as _schedule_next_comment_crawl,
    schedule_next_detail_crawl as _schedule_next_detail_crawl,
)
from app.services.content.caption_cleaner import clean_caption
from app.services.media_storage import store_instagram_media_for_content
from app.repositories.platform_repository import require_social_platform
from app.repositories.app_settings_repository import get_content_mature_hours

DETAIL_RETRY_STATUSES = ("WAITING", "PENDING", "PARTIAL", "FAILED")
COMMENT_DETAIL_READY_STATUSES = ("DONE", "PARTIAL")
COMMENT_PENDING_STATUSES = ("WAITING", "PENDING", "PARTIAL", "SKIPPED")
MATURE_READY_STATUS = "MATURE"
COMMENT_TARGET_TOLERANCE_RATIO = 0.7
COMMENT_TARGET_TOLERANCE_MIN_TARGET = 250
COMMENT_NO_PROGRESS_LIMIT = 2
DETAIL_FAILURE_RETRY_MINUTES = 30
COMMENT_CRAWL_DISABLED_REASON = "comment_crawl_disabled"
COMMENT_CRAWL_BELOW_MIN_REASON = "below_min_comment_count"
COMMENT_COUNT_UNAVAILABLE_REASON = "comment_count_unavailable"
COMMENT_TARGET_MISSING_REASON = "target_account_missing"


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
            return datetime.strptime(normalized, fmt).replace(tzinfo=UTC)
        except ValueError:
            continue
    return None


def _content_shortcode_from_url(url: str) -> str | None:
    text = _clean(url).strip("/")
    if not text:
        return None
    parts = text.split("/")
    return parts[-1] if parts else None


def _platform_code(platform: PlatformName) -> str | None:
    normalized_code = _clean(require_social_platform(platform).platform_code).upper()
    return normalized_code or None


def _build_content_external_id(platform: PlatformName, shortcode: str | None) -> str | None:
    platform_code = _platform_code(platform)
    if not platform_code:
        return None
    normalized_shortcode = _clean(shortcode)
    if not normalized_shortcode:
        return None
    return f"{platform_code}-{normalized_shortcode}"


def _build_comment_external_id(
    platform: PlatformName,
    comment_external_id: str | None,
) -> str | None:
    platform_code = _platform_code(platform)
    if not platform_code:
        return None
    normalized_comment_external_id = _clean(comment_external_id)
    if not normalized_comment_external_id:
        return None
    prefix = f"{platform_code}-"
    if normalized_comment_external_id.startswith(prefix):
        return normalized_comment_external_id
    return f"{prefix}{normalized_comment_external_id}"


def _fetch_target_comment_rule(
    cursor,
    *,
    platform: PlatformName,
    target_account_id: int | None,
) -> dict[str, Any]:
    if target_account_id is None:
        return {
            "target_exists": False,
            "comments_enabled": False,
            "comments_crawl_mode": "MIN_COMMENT_COUNT",
            "comments_min_count": 500,
        }

    cursor.execute(
        """
        select
            true as target_exists,
            coalesce(comments_enabled, true) as comments_enabled,
            coalesce(comments_crawl_mode, 'MIN_COMMENT_COUNT') as comments_crawl_mode,
            coalesce(comments_min_count, 500) as comments_min_count
        from social_target_accounts
        where id = %s
          and platform = %s
        """,
        (target_account_id, platform),
    )
    row = cursor.fetchone()
    if row is None:
        return {
            "target_exists": False,
            "comments_enabled": False,
            "comments_crawl_mode": "MIN_COMMENT_COUNT",
            "comments_min_count": 500,
        }
    return {
        "target_exists": bool(row[0]),
        "comments_enabled": bool(row[1]),
        "comments_crawl_mode": str(row[2] or "MIN_COMMENT_COUNT").strip().upper(),
        "comments_min_count": int(row[3] or 500),
    }


def _comment_crawl_state_for_count(
    *,
    comment_count: int | None,
    target_rule: dict[str, Any],
    published_at: datetime | None,
    first_discovered_at: datetime | None,
    now: datetime,
    maturity_hours: int,
) -> tuple[str, str | None, datetime | None]:
    if comment_count == 0:
        return "DONE", "no_comments", None

    next_comment_crawl_at = _calculate_next_comment_crawl_at(
        published_at,
        first_discovered_at,
        now,
        maturity_hours,
    )
    if comment_count is None:
        return "SKIPPED", COMMENT_COUNT_UNAVAILABLE_REASON, next_comment_crawl_at
    if not target_rule["target_exists"]:
        return "SKIPPED", COMMENT_TARGET_MISSING_REASON, next_comment_crawl_at
    if not target_rule["comments_enabled"]:
        return "SKIPPED", COMMENT_CRAWL_DISABLED_REASON, next_comment_crawl_at

    comments_crawl_mode = str(target_rule["comments_crawl_mode"] or "MIN_COMMENT_COUNT").strip().upper()
    comments_min_count = int(target_rule["comments_min_count"] or 500)
    if comments_crawl_mode == "MIN_COMMENT_COUNT" and comment_count < comments_min_count:
        return "SKIPPED", COMMENT_CRAWL_BELOW_MIN_REASON, next_comment_crawl_at

    return "WAITING", None, next_comment_crawl_at


def _upsert_social_user(
    cursor,
    *,
    platform: PlatformName,
    username: str | None,
    username_picture_url: str | None,
) -> int | None:
    normalized_username = _clean(username)
    if not normalized_username:
        return None
    now = datetime.now(UTC)
    cursor.execute(
        """
        insert into social_user (
            platform, username, username_picture_url, created_at, updated_at
        ) values (
            %s, %s, %s, %s, %s
        )
        on conflict (platform, username) do update
        set username_picture_url = coalesce(excluded.username_picture_url, social_user.username_picture_url),
            updated_at = excluded.updated_at
        returning id
        """,
        (
            platform,
            normalized_username,
            _clean(username_picture_url) or None,
            now,
            now,
        ),
    )
    row = cursor.fetchone()
    return int(row[0]) if row and row[0] is not None else None


def _normalize_content_url(platform: PlatformName, url: Any) -> str:
    text = _clean(url)
    if not text:
        return ""
    if text.startswith(("http://", "https://")):
        return text
    try:
        base_url = require_social_platform(platform).base_url
    except ValueError:
        return text
    return urljoin(base_url.rstrip("/") + "/", text.lstrip("/"))


def normalize_content_url(platform: PlatformName, url: Any) -> str:
    return _normalize_content_url(platform, url)


def _detail_status_for_row(row: dict[str, Any]) -> str:
    has_published_at = bool(_clean(row.get("posted_at")))
    has_supporting_data = bool(
        _clean(row.get("caption"))
        or _clean(row.get("username"))
        or _clean(row.get("content_type"))
        or _clean(row.get("likes"))
        or _clean(row.get("comments"))
        or _clean(row.get("reposts"))
    )
    return "DONE" if has_published_at and has_supporting_data else "PARTIAL"


def _resolve_engagement_final(
    *,
    detail_status: str,
    comment_status: str,
    scheduled_is_final: bool,
) -> bool:
    if detail_status == "DONE" and comment_status == "DONE":
        return True
    return scheduled_is_final


def _row_to_content_item(row: tuple[Any, ...]) -> dict[str, Any]:
    return {
        "id": int(row[0]),
        "target_account_id": row[1],
        "content_url": row[2],
        "content_type": row[3],
        "author_username": row[4],
        "caption": row[5],
        "like_count": row[6],
        "comment_count": row[7],
        "share_count": row[8],
        "published_at": row[9],
        "detail_status": row[10],
        "comment_status": row[11],
        "maturity_status": row[12],
        "mature_at": row[13],
        "first_discovered_at": row[14],
        "last_seen_at": row[15],
        "next_detail_crawl_at": row[16],
        "next_comment_crawl_at": row[17],
        "last_detail_crawled_at": row[18],
        "last_comment_crawled_at": row[19],
        "comments_collected_count": row[20],
        "is_engagement_final": row[21],
        "comment_status_reason": row[22] if len(row) > 22 else None,
        "comment_no_progress_runs": row[23] if len(row) > 23 else 0,
    }


def upsert_discovered_posts(
    *,
    platform: PlatformName,
    target_account_id: int | None,
    rows: list[dict[str, Any]],
) -> dict[str, int]:
    inserted = 0
    existing = 0
    processed = 0
    now = datetime.now(UTC)

    with db_connection() as connection:
        with connection.cursor() as cursor:
            for row in rows:
                content_url = _normalize_content_url(platform, row.get("post_url"))
                if not content_url:
                    continue
                shortcode = _content_shortcode_from_url(content_url)
                external_id = _build_content_external_id(platform, shortcode)
                if not external_id:
                    continue
                processed += 1
                cursor.execute(
                    """
                    select id, media_url
                    from social_contents
                    where platform = %s and external_id = %s
                    """,
                    (platform, external_id),
                )
                found = cursor.fetchone()
                if found:
                    existing += 1
                    stored_media_url = None
                    if not _clean(found[1]):
                        stored_media_url = store_instagram_media_for_content(
                            platform=platform,
                            target_account_id=target_account_id,
                            shortcode=shortcode,
                            media_url=_clean(row.get("media_url")),
                        )
                    cursor.execute(
                        """
                        update social_contents
                        set target_account_id = coalesce(%s, target_account_id),
                            external_id = coalesce(%s, external_id),
                            shortcode = coalesce(%s, shortcode),
                            content_type = coalesce(nullif(%s, ''), content_type),
                            media_type = coalesce(nullif(%s, ''), media_type),
                            author_username = coalesce(nullif(%s, ''), author_username),
                            media_url = coalesce(nullif(%s, ''), media_url),
                            detail_status = coalesce(detail_status, 'WAITING'),
                            comment_status_reason = case
                                when comment_status is null then coalesce(comment_status_reason, 'comment_count_unavailable')
                                else comment_status_reason
                            end,
                            comment_status = coalesce(comment_status, 'SKIPPED'),
                            maturity_status = coalesce(nullif(maturity_status, ''), 'UNKNOWN'),
                            last_seen_at = %s,
                            updated_at = %s
                        where platform = %s and external_id = %s
                        """,
                        (
                            target_account_id,
                            external_id,
                            shortcode,
                            _clean(row.get("content_type")),
                            _clean(row.get("media_type")),
                            _clean(row.get("username")),
                            stored_media_url,
                            now,
                            now,
                            platform,
                            external_id,
                        ),
                    )
                    continue

                inserted += 1
                stored_media_url = store_instagram_media_for_content(
                    platform=platform,
                    target_account_id=target_account_id,
                    shortcode=shortcode,
                    media_url=_clean(row.get("media_url")),
                )
                cursor.execute(
                    """
                    insert into social_contents (
                        platform, target_account_id, external_id, shortcode, content_url, content_type,
                        media_type, author_username, media_url, detail_status, comment_status,
                        comment_status_reason, maturity_status, mature_at, next_detail_crawl_at, next_comment_crawl_at,
                        first_discovered_at, last_seen_at, created_at, updated_at
                    ) values (
                        %s, %s, %s, %s, %s, %s,
                        %s, %s, %s, %s, %s,
                        %s, %s, %s, %s, %s, %s,
                        %s, %s, %s
                    )
                    """,
                    (
                        platform,
                        target_account_id,
                        external_id,
                        shortcode,
                        content_url,
                        _clean(row.get("content_type")) or None,
                        _clean(row.get("media_type")) or None,
                        _clean(row.get("username")) or None,
                        stored_media_url,
                        "WAITING",
                        "SKIPPED",
                        COMMENT_COUNT_UNAVAILABLE_REASON,
                        "UNKNOWN",
                        None,
                        now,
                        None,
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
    target_account_id: int | None,
    row: dict[str, Any],
) -> dict[str, int]:
    content_url = _normalize_content_url(platform, row.get("post_url"))
    if not content_url:
        return {"processed": 0, "succeeded": 0, "failed": 1}
    shortcode = _content_shortcode_from_url(content_url)
    external_id = _build_content_external_id(platform, shortcode)
    if not external_id:
        return {"processed": 0, "succeeded": 0, "failed": 1}

    now = datetime.now(UTC)
    detail_status = _detail_status_for_row(row)
    published_at = _to_datetime(row.get("posted_at"))
    parsed_comment_count = _to_int(row.get("comments"))
    caption_raw = _clean(row.get("caption")) or None
    caption_cleaned = clean_caption(caption_raw)
    with db_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                select first_discovered_at, published_at, comment_status,
                       last_comment_crawled_at, next_comment_crawl_at, comment_status_reason,
                       target_account_id, comment_count
                from social_contents
                where platform = %s and external_id = %s
                """,
                (platform, external_id),
            )
            existing = cursor.fetchone()
            first_discovered_at = existing[0] if existing else None
            effective_published_at = published_at or (existing[1] if existing else None)
            existing_comment_status = existing[2] if existing else None
            existing_last_comment_crawled_at = existing[3] if existing else None
            existing_next_comment_crawl_at = existing[4] if existing else None
            existing_comment_status_reason = existing[5] if existing else None
            existing_target_account_id = existing[6] if existing else None
            existing_comment_count = existing[7] if existing else None
            effective_target_account_id = target_account_id or existing_target_account_id
            content_mature_hours = get_content_mature_hours(cursor)
            maturity_status = _calculate_maturity_status(
                effective_published_at,
                now,
                content_mature_hours,
            )
            mature_at = _calculate_mature_at(effective_published_at, content_mature_hours)
            next_detail_crawl_at, scheduled_is_engagement_final = _schedule_next_detail_crawl(
                published_at=effective_published_at,
                first_discovered_at=first_discovered_at,
                now=now,
                maturity_hours=content_mature_hours,
            )
            effective_comment_count = (
                parsed_comment_count
                if parsed_comment_count is not None
                else existing_comment_count
            )
            next_comment_crawl_at = existing_next_comment_crawl_at
            if existing_last_comment_crawled_at is None and (
                existing_comment_status not in {"PARTIAL", "DONE"}
                or existing_comment_status_reason == "no_comments"
            ):
                target_rule = (
                    {
                        "target_exists": True,
                        "comments_enabled": True,
                        "comments_crawl_mode": "ALL",
                        "comments_min_count": 500,
                    }
                    if effective_comment_count == 0
                    else _fetch_target_comment_rule(
                        cursor,
                        platform=platform,
                        target_account_id=effective_target_account_id,
                    )
                )
                comment_status, comment_status_reason, next_comment_crawl_at = _comment_crawl_state_for_count(
                    comment_count=effective_comment_count,
                    target_rule=target_rule,
                    published_at=effective_published_at,
                    first_discovered_at=first_discovered_at,
                    now=now,
                    maturity_hours=content_mature_hours,
                )
            else:
                comment_status = existing_comment_status or "WAITING"
                comment_status_reason = None
            is_engagement_final = _resolve_engagement_final(
                detail_status=detail_status,
                comment_status=comment_status,
                scheduled_is_final=scheduled_is_engagement_final,
            )
            cursor.execute(
                """
                insert into social_contents (
                    platform, target_account_id, external_id, shortcode, content_url, content_type,
                    author_username, caption, caption_clean, like_count, comment_count, share_count, published_at,
                    hashtags, detail_status, comment_status, maturity_status, mature_at,
                    comment_status_reason, last_detail_crawled_at, next_detail_crawl_at, next_comment_crawl_at,
                    is_engagement_final, first_discovered_at, last_seen_at, created_at, updated_at
                ) values (
                    %s, %s, %s, %s, %s, %s,
                    %s, %s, %s, %s, %s, %s,
                    %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s
                )
                on conflict (platform, external_id) do update
                set target_account_id = coalesce(excluded.target_account_id, social_contents.target_account_id),
                    external_id = coalesce(excluded.external_id, social_contents.external_id),
                    shortcode = coalesce(excluded.shortcode, social_contents.shortcode),
                    content_url = coalesce(excluded.content_url, social_contents.content_url),
                    content_type = coalesce(excluded.content_type, social_contents.content_type),
                    author_username = coalesce(excluded.author_username, social_contents.author_username),
                    caption = coalesce(excluded.caption, social_contents.caption),
                    caption_clean = coalesce(excluded.caption_clean, social_contents.caption_clean),
                    like_count = coalesce(excluded.like_count, social_contents.like_count),
                    comment_count = coalesce(excluded.comment_count, social_contents.comment_count),
                    share_count = coalesce(excluded.share_count, social_contents.share_count),
                    published_at = coalesce(excluded.published_at, social_contents.published_at),
                    hashtags = coalesce(excluded.hashtags, social_contents.hashtags),
                    detail_status = excluded.detail_status,
                    maturity_status = excluded.maturity_status,
                    mature_at = excluded.mature_at,
                    comment_status = case
                        when excluded.comment_count = 0 then 'DONE'
                        when social_contents.last_comment_crawled_at is null
                             and (
                                 coalesce(social_contents.comment_status, 'SKIPPED') not in ('PARTIAL', 'DONE')
                                 or coalesce(social_contents.comment_status_reason, '') = 'no_comments'
                             )
                        then excluded.comment_status
                        else coalesce(social_contents.comment_status, excluded.comment_status, 'SKIPPED')
                    end,
                    comment_status_reason = case
                        when excluded.comment_count = 0 then 'no_comments'
                        when social_contents.last_comment_crawled_at is null
                             and (
                                 coalesce(social_contents.comment_status, 'SKIPPED') not in ('PARTIAL', 'DONE')
                                 or coalesce(social_contents.comment_status_reason, '') = 'no_comments'
                             )
                        then excluded.comment_status_reason
                        else social_contents.comment_status_reason
                    end,
                    comment_no_progress_runs = case
                        when excluded.comment_count = 0 then 0
                        else social_contents.comment_no_progress_runs
                    end,
                    last_detail_crawled_at = excluded.last_detail_crawled_at,
                    next_detail_crawl_at = excluded.next_detail_crawl_at,
                    next_comment_crawl_at = case
                        when social_contents.last_comment_crawled_at is null
                             and (
                                 coalesce(social_contents.comment_status, 'WAITING') not in ('PARTIAL', 'DONE')
                                 or coalesce(social_contents.comment_status_reason, '') = 'no_comments'
                             )
                        then excluded.next_comment_crawl_at
                        else social_contents.next_comment_crawl_at
                    end,
                    is_engagement_final = excluded.is_engagement_final,
                    last_seen_at = excluded.last_seen_at,
                    updated_at = excluded.updated_at
                """,
                (
                    platform,
                    target_account_id,
                    external_id,
                    shortcode,
                    content_url,
                    _clean(row.get("content_type")) or None,
                    _clean(row.get("username")) or None,
                    caption_raw,
                    caption_cleaned,
                    _to_int(row.get("likes")),
                    _to_int(row.get("comments")),
                    _to_int(row.get("reposts")),
                    published_at,
                    _clean(row.get("hashtags")) or None,
                    detail_status,
                    comment_status,
                    maturity_status,
                    mature_at,
                    comment_status_reason,
                    now,
                    next_detail_crawl_at,
                    next_comment_crawl_at,
                    is_engagement_final,
                    now,
                    now,
                    now,
                    now,
                ),
            )
        connection.commit()

    return {"processed": 1, "succeeded": 1, "failed": 0}


def get_content_id_by_url(platform: PlatformName, content_url: str) -> int | None:
    normalized_url = _normalize_content_url(platform, content_url)
    with db_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                select id
                from social_contents
                where platform = %s and content_url = %s
                """,
                (platform, normalized_url),
            )
            row = cursor.fetchone()
    return int(row[0]) if row else None


def get_content_comment_count_by_url(platform: PlatformName, content_url: str) -> int | None:
    normalized_url = _normalize_content_url(platform, content_url)
    with db_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                select comment_count
                from social_contents
                where platform = %s and content_url = %s
                """,
                (platform, normalized_url),
            )
            row = cursor.fetchone()
    return int(row[0]) if row and row[0] is not None else None


def list_content_urls(
    platform: PlatformName,
    *,
    target_account_id: int | None = None,
) -> list[str]:
    with db_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                select content_url
                from social_contents
                where platform = %s
                  and (%s::bigint is null or target_account_id = %s::bigint)
                order by first_discovered_at asc, id asc
                """,
                (platform, target_account_id, target_account_id),
            )
            rows = cursor.fetchall()
    return [_normalize_content_url(platform, row[0]) for row in rows if _clean(row[0])]


def list_existing_content_urls(
    platform: PlatformName,
    urls: list[str],
    *,
    target_account_id: int | None = None,
    batch_size: int = 500,
) -> set[str]:
    normalized_urls = sorted({_normalize_content_url(platform, url) for url in urls if _clean(url)})
    if not normalized_urls:
        return set()

    existing: set[str] = set()
    effective_batch_size = max(1, int(batch_size))
    with db_connection() as connection:
        with connection.cursor() as cursor:
            for index in range(0, len(normalized_urls), effective_batch_size):
                batch = normalized_urls[index : index + effective_batch_size]
                cursor.execute(
                    """
                    select content_url
                    from social_contents
                    where platform = %s
                      and (%s::bigint is null or target_account_id = %s::bigint)
                      and content_url = any(%s::text[])
                    """,
                    (platform, target_account_id, target_account_id, batch),
                )
                existing.update(
                    _normalize_content_url(platform, row[0])
                    for row in cursor.fetchall()
                    if _clean(row[0])
                )
    return existing


def list_due_detail_contents(
    platform: PlatformName,
    *,
    limit: int,
    target_account_id: int | None = None,
) -> list[dict[str, Any]]:
    with db_connection() as connection:
        with connection.cursor() as cursor:
            content_mature_hours = get_content_mature_hours(cursor)
            cursor.execute(
                """
                select id, target_account_id, content_url, content_type, author_username, caption,
                       like_count, comment_count, share_count, published_at, detail_status,
                       comment_status, maturity_status, mature_at, first_discovered_at, last_seen_at,
                       next_detail_crawl_at, next_comment_crawl_at, last_detail_crawled_at, last_comment_crawled_at,
                       comments_collected_count, is_engagement_final, comment_status_reason,
                       comment_no_progress_runs
                from social_contents
                where platform = %s
                  and detail_status = any(%s::text[])
                  and (
                    (
                      published_at is null
                    )
                    or (
                      maturity_status = 'IMMATURE'
                      and published_at is not null
                      and published_at + (%s::integer * interval '1 hour') <= now()
                    )
                    or (
                      maturity_status = 'MATURE'
                      and published_at is not null
                      and published_at + (%s::integer * interval '1 hour') <= now()
                      and next_detail_crawl_at <= now()
                      and coalesce(is_engagement_final, false) = false
                    )
                  )
                  and (%s::bigint is null or target_account_id = %s::bigint)
                order by first_discovered_at asc
                limit %s
                """,
                (
                    platform,
                    list(DETAIL_RETRY_STATUSES),
                    content_mature_hours,
                    content_mature_hours,
                    target_account_id,
                    target_account_id,
                    limit,
                ),
            )
            rows = cursor.fetchall()
    return [
        {
            **_row_to_content_item(row),
            "content_url": _normalize_content_url(platform, row[2]),
        }
        for row in rows
    ]


def list_due_comment_contents(
    platform: PlatformName,
    *,
    limit: int,
    target_account_id: int | None = None,
    comments_crawl_mode: str | None = None,
    comments_min_count: int | None = None,
) -> list[dict[str, Any]]:
    effective_comments_crawl_mode = str(comments_crawl_mode or "ALL").strip().upper()
    effective_comments_min_count = (
        max(0, int(comments_min_count))
        if comments_min_count is not None
        else 500
    )
    with db_connection() as connection:
        with connection.cursor() as cursor:
            content_mature_hours = get_content_mature_hours(cursor)
            cursor.execute(
                """
                select id, target_account_id, content_url, content_type, author_username, caption,
                       like_count, comment_count, share_count, published_at, detail_status,
                       comment_status, maturity_status, mature_at, first_discovered_at, last_seen_at,
                       next_detail_crawl_at, next_comment_crawl_at, last_detail_crawled_at, last_comment_crawled_at,
                       comments_collected_count, is_engagement_final, comment_status_reason,
                       comment_no_progress_runs
                from social_contents
                where platform = %s
                  and detail_status = any(%s::text[])
                  and maturity_status = %s
                  and published_at is not null
                  and published_at + (%s::integer * interval '1 hour') <= now()
                  and comment_status = any(%s::text[])
                  and coalesce(comment_count, 0) > 0
                  and next_comment_crawl_at <= now()
                  and (
                    %s::text <> 'MIN_COMMENT_COUNT'
                    or comment_count >= %s::integer
                  )
                  and (%s::bigint is null or target_account_id = %s::bigint)
                order by next_comment_crawl_at asc, first_discovered_at asc
                limit %s
                """,
                (
                    platform,
                    list(COMMENT_DETAIL_READY_STATUSES),
                    MATURE_READY_STATUS,
                    content_mature_hours,
                    list(COMMENT_PENDING_STATUSES),
                    effective_comments_crawl_mode,
                    effective_comments_min_count,
                    target_account_id,
                    target_account_id,
                    limit,
                ),
            )
            rows = cursor.fetchall()
    return [
        {
            **_row_to_content_item(row),
            "content_url": _normalize_content_url(platform, row[2]),
        }
        for row in rows
    ]


def mark_detail_crawl_failed(
    *,
    platform: PlatformName,
    content_id: int,
) -> None:
    now = datetime.now(UTC)
    with db_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                update social_contents
                set detail_status = 'FAILED',
                    last_detail_crawled_at = %s,
                    next_detail_crawl_at = %s,
                    updated_at = %s
                where id = %s and platform = %s
                """,
                (
                    now,
                    now + timedelta(minutes=DETAIL_FAILURE_RETRY_MINUTES),
                    now,
                    content_id,
                    platform,
                ),
            )
        connection.commit()


def upsert_comments(
    *,
    platform: PlatformName,
    content_id: int,
    rows: list[dict[str, Any]],
    label_map: dict[str, str],
) -> dict[str, int]:
    processed = 0
    failed = 0
    stored_count = 0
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
                if not comment_text:
                    continue
                username = field(row, "username")
                processed += 1
                comment_url = field(row, "comment_url")
                comment_external_id = field(row, "comment_external_id")
                if not comment_external_id:
                    comment_external_id = comment_url or f"{username}:{comment_text[:80]}"
                comment_external_id = _build_comment_external_id(
                    platform,
                    comment_external_id,
                )
                if not comment_external_id:
                    failed += 1
                    continue
                username_picture_url = field(row, "username_picture_url") or None
                social_user_id = _upsert_social_user(
                    cursor,
                    platform=platform,
                    username=username or None,
                    username_picture_url=username_picture_url,
                )
                try:
                    cursor.execute(
                        """
                        insert into social_comments (
                            platform, content_id, social_user_id, comment_external_id, parent_comment_id, username,
                            username_picture_url, comment_text, like_count, reply_count, commented_at,
                            comment_url, created_at, updated_at
                        ) values (
                            %s, %s, %s, %s, %s,
                            %s, %s, %s, %s, %s,
                            %s, %s, %s, %s
                        )
                        on conflict (content_id, comment_external_id) do update
                        set social_user_id = coalesce(excluded.social_user_id, social_comments.social_user_id),
                            parent_comment_id = coalesce(excluded.parent_comment_id, social_comments.parent_comment_id),
                            username = coalesce(excluded.username, social_comments.username),
                            username_picture_url = coalesce(excluded.username_picture_url, social_comments.username_picture_url),
                            comment_text = coalesce(excluded.comment_text, social_comments.comment_text),
                            like_count = coalesce(excluded.like_count, social_comments.like_count),
                            reply_count = coalesce(excluded.reply_count, social_comments.reply_count),
                            commented_at = coalesce(excluded.commented_at, social_comments.commented_at),
                            comment_url = coalesce(excluded.comment_url, social_comments.comment_url),
                            updated_at = excluded.updated_at
                        """,
                        (
                            platform,
                            content_id,
                            social_user_id,
                            comment_external_id,
                            field(row, "parent_comment_id"),
                            username or None,
                            username_picture_url,
                            comment_text,
                            _to_int(field(row, "like_count", "likes")),
                            _to_int(field(row, "reply_count", "replies")),
                            _to_datetime(field(row, "commented_at", "posted_at")),
                            comment_url or None,
                            now,
                            now,
                        ),
                    )
                except Exception:
                    failed += 1
            cursor.execute(
                """
                select count(*)
                from social_comments
                where platform = %s and content_id = %s
                """,
                (platform, content_id),
            )
            stored_count = int(cursor.fetchone()[0])
        connection.commit()

    return {
        "processed": processed,
        "collected_comments": stored_count,
        "failed": failed,
    }


def finalize_comment_crawl(
    *,
    platform: PlatformName,
    content_id: int,
    collected_comments: int,
    target_comments: int | None,
    status_reason: str | None = None,
) -> None:
    now = datetime.now(UTC)
    with db_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                select published_at, first_discovered_at, comments_collected_count, comment_no_progress_runs,
                       detail_status
                from social_contents
                where id = %s and platform = %s
                """,
                (content_id, platform),
            )
            row = cursor.fetchone()
            if row is None:
                connection.commit()
                return
            published_at, first_discovered_at, existing_collected, existing_no_progress_runs, detail_status = row
            previous_collected = int(existing_collected or 0)
            total_collected = max(previous_collected, int(collected_comments or 0))
            progress_made = total_collected > previous_collected
            no_progress_runs = 0 if progress_made else int(existing_no_progress_runs or 0) + 1
            effective_status_reason = status_reason
            if not progress_made and status_reason == "target_extracted_row_count_reached":
                effective_status_reason = "target_count_reached_without_saved_progress"
            next_comment_crawl_at, scheduled_is_engagement_final = _schedule_next_comment_crawl(
                published_at=published_at,
                first_discovered_at=first_discovered_at,
                now=now,
            )
            tolerance_reached = (
                target_comments is not None
                and target_comments >= COMMENT_TARGET_TOLERANCE_MIN_TARGET
                and effective_status_reason == "reached_end"
                and (total_collected / target_comments) >= COMMENT_TARGET_TOLERANCE_RATIO
            )
            if target_comments is not None and total_collected >= target_comments:
                comment_status = "DONE"
                effective_reason = "target_reached"
                no_progress_runs = 0
                next_comment_crawl_at = None
            elif effective_status_reason == "target_count_reached_without_saved_progress":
                comment_status = "FAILED"
                effective_reason = "target_count_reached_without_saved_progress"
                next_comment_crawl_at = None
            elif effective_status_reason == "target_extracted_row_count_reached":
                comment_status = "DONE"
                effective_reason = "target_extracted_row_count_reached"
                no_progress_runs = 0
                next_comment_crawl_at = None
            elif effective_status_reason == "reached_end":
                comment_status = "DONE"
                effective_reason = (
                    "target_tolerance_reached_end" if tolerance_reached else "reached_end"
                )
                no_progress_runs = 0
                next_comment_crawl_at = None
            elif tolerance_reached:
                comment_status = "DONE"
                effective_reason = "target_tolerance_reached_end"
                no_progress_runs = 0
                next_comment_crawl_at = None
            elif no_progress_runs >= COMMENT_NO_PROGRESS_LIMIT:
                comment_status = "DONE"
                effective_reason = "no_progress_limit_reached"
                next_comment_crawl_at = None
            else:
                comment_status = "PARTIAL"
                effective_reason = effective_status_reason or "target_not_reached"
            is_engagement_final = _resolve_engagement_final(
                detail_status=detail_status,
                comment_status=comment_status,
                scheduled_is_final=scheduled_is_engagement_final,
            )
            cursor.execute(
                """
                update social_contents
                set comments_collected_count = %s,
                    comment_status = %s,
                    comment_status_reason = %s,
                    comment_no_progress_runs = %s,
                    last_comment_crawled_at = %s,
                    next_comment_crawl_at = %s,
                    is_engagement_final = coalesce(is_engagement_final, false) or %s,
                    updated_at = %s
                where id = %s and platform = %s
                """,
                (
                    total_collected,
                    comment_status,
                    effective_reason,
                    no_progress_runs,
                    now,
                    next_comment_crawl_at,
                    is_engagement_final,
                    now,
                    content_id,
                    platform,
                ),
            )
        connection.commit()
