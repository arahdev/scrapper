from collections.abc import Callable
from typing import Any

from app.config import settings
from app.session_runtime import SESSION


def _clean(value: Any) -> str:
    return str(value or "").strip()


def _to_positive_int(value: Any) -> int | None:
    try:
        parsed = int(value)
    except (TypeError, ValueError):
        return None
    return parsed if parsed > 0 else None


def _merge_rows(
    rows: list[dict[str, Any]],
    *,
    merged_rows: list[dict[str, Any]],
    seen_urls: set[str],
    known_post_urls: set[str],
    existing_streak: int,
) -> tuple[int, int, int]:
    appended = 0
    new_posts = 0

    for row in rows:
        post_url = _clean(row.get("post_url"))
        if not post_url or post_url in seen_urls:
            continue
        seen_urls.add(post_url)
        merged_rows.append(row)
        appended += 1
        if post_url in known_post_urls:
            existing_streak += 1
        else:
            new_posts += 1
            existing_streak = 0

    return appended, new_posts, existing_streak


def _processing_rows(preview: dict[str, Any] | None) -> list[dict[str, Any]]:
    if not preview:
        return []
    return list(preview.get("processing_rows") or preview.get("raw_rows") or [])


def _preview_rows(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    limit = max(0, int(settings.preview_row_limit))
    return rows[:limit]


def run_post_scroll_loop(
    initial_preview: dict[str, Any],
    execution_options: dict[str, Any] | None,
    *,
    should_stop: Callable[[], bool] | None = None,
) -> dict[str, Any]:
    options = execution_options or {}
    max_scroll = max(0, int(options.get("max_scroll") or 0))
    stop_after_no_new_items = max(1, int(options.get("stop_after_no_new_items") or 3))
    max_posts = _to_positive_int(options.get("max_posts"))
    max_new_posts = _to_positive_int(options.get("max_new_posts"))
    stop_after_existing_items = _to_positive_int(options.get("stop_after_existing_items"))
    min_delay = max(0.0, float(options.get("min_delay") or 0.75))
    max_delay = max(min_delay, float(options.get("max_delay") or 1.5))
    known_post_urls = {_clean(item) for item in (options.get("known_post_urls") or []) if _clean(item)}

    merged_rows: list[dict[str, Any]] = []
    seen_urls: set[str] = set()
    existing_streak = 0
    new_post_count = 0
    no_new_streak = 0
    scroll_attempts = 0
    preview = initial_preview
    stop_reason = "max_scroll_reached"

    appended, discovered_new_posts, existing_streak = _merge_rows(
        _processing_rows(initial_preview),
        merged_rows=merged_rows,
        seen_urls=seen_urls,
        known_post_urls=known_post_urls,
        existing_streak=existing_streak,
    )
    new_post_count += discovered_new_posts

    while True:
        if should_stop is not None and should_stop():
            stop_reason = "cancelled"
            break
        total_posts = len(merged_rows)
        if max_posts is not None and total_posts >= max_posts:
            stop_reason = "max_posts_reached"
            break
        if max_new_posts is not None and new_post_count >= max_new_posts:
            stop_reason = "max_new_posts_reached"
            break
        if stop_after_existing_items is not None and existing_streak >= stop_after_existing_items:
            stop_reason = "stop_after_existing_items"
            break
        if scroll_attempts >= max_scroll:
            stop_reason = "max_scroll_reached"
            break

        preview = SESSION.scroll_once(min_delay=min_delay, max_delay=max_delay)
        scroll_attempts += 1
        appended, discovered_new_posts, existing_streak = _merge_rows(
            _processing_rows(preview),
            merged_rows=merged_rows,
            seen_urls=seen_urls,
            known_post_urls=known_post_urls,
            existing_streak=existing_streak,
        )
        new_post_count += discovered_new_posts

        if appended == 0:
            no_new_streak += 1
        else:
            no_new_streak = 0

        if no_new_streak >= stop_after_no_new_items:
            stop_reason = "stop_after_no_new_items"
            break

    final_rows = merged_rows
    if max_posts is not None:
        final_rows = final_rows[:max_posts]

    result = dict(preview or initial_preview)
    preview_rows = _preview_rows(final_rows)
    result["processing_rows"] = final_rows
    result["raw_rows"] = preview_rows
    result["rows"] = preview_rows
    result["extracted_row_count"] = len(final_rows)
    result["source_row_count"] = len(final_rows)
    result["candidate_count"] = len(final_rows)
    result["scroll_plan"] = {
        "max_scroll": max_scroll,
        "scroll_attempts": scroll_attempts,
        "stop_after_no_new_items": stop_after_no_new_items,
        "stop_after_existing_items": stop_after_existing_items,
        "max_posts": max_posts,
        "max_new_posts": max_new_posts,
        "new_posts_collected": min(new_post_count, len(final_rows)),
        "known_posts_seen": max(0, len(final_rows) - min(new_post_count, len(final_rows))),
        "stop_reason": stop_reason,
    }
    return result
