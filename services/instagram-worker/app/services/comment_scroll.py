from collections.abc import Callable
from typing import Any

from app.session_runtime import SESSION


def run_comment_scroll_loop(
    initial_preview: dict[str, Any],
    execution_options: dict[str, Any] | None,
    *,
    should_stop: Callable[[], bool] | None = None,
) -> dict[str, Any]:
    options = execution_options or {}
    if not options.get("auto_scroll_comments"):
        return initial_preview

    max_scroll = max(0, int(options.get("max_scroll") or 0))
    stop_after_no_new_items = max(1, int(options.get("stop_after_no_new_items") or 3))
    reached_end_confirmations = max(1, int(options.get("reached_end_confirmations") or 3))
    warmup_scroll_rounds = max(0, int(options.get("warmup_scroll_rounds") or 2))
    target_comment_count = options.get("target_comment_count")
    if target_comment_count is not None:
        target_comment_count = max(0, int(target_comment_count))
    min_delay = max(0.0, float(options.get("min_delay") or 0.75))
    max_delay = max(min_delay, float(options.get("max_delay") or 1.5))

    preview = initial_preview
    current_count = int(preview.get("extracted_row_count") or 0)
    no_new_streak = 0
    reached_end_streak = 0
    stop_reason = "max_scroll_reached"

    if target_comment_count == 0:
        preview["scroll_plan"] = {
            "enabled": True,
            "performed_scrolls": 0,
            "target_comment_count": 0,
            "stop_reason": "comment_count_zero",
        }
        return preview

    for attempt in range(max_scroll):
        if should_stop is not None and should_stop():
            stop_reason = "cancelled"
            break
        if target_comment_count is not None and current_count >= target_comment_count:
            stop_reason = "target_extracted_row_count_reached"
            break

        preview = SESSION.scroll_once(min_delay=min_delay, max_delay=max_delay)
        next_count = int(preview.get("extracted_row_count") or 0)
        progress_made = next_count > current_count
        if progress_made:
            no_new_streak = 0
            reached_end_streak = 0
        else:
            no_new_streak += 1
        if bool((preview.get("scroll") or {}).get("reached_end")) and not progress_made:
            reached_end_streak += 1
        elif not progress_made:
            reached_end_streak = 0
        current_count = max(current_count, next_count)
        in_warmup = attempt < warmup_scroll_rounds

        if target_comment_count is not None and current_count >= target_comment_count:
            stop_reason = "target_extracted_row_count_reached"
            break
        if not in_warmup and no_new_streak >= stop_after_no_new_items:
            stop_reason = "stop_after_no_new_items"
            break
        if not in_warmup and reached_end_streak >= reached_end_confirmations:
            stop_reason = "reached_end"
            break
    else:
        attempt = max_scroll - 1 if max_scroll > 0 else -1

    preview["scroll_plan"] = {
        "enabled": True,
        "performed_scrolls": max(0, attempt + 1),
        "target_comment_count": target_comment_count,
        "stop_after_no_new_items": stop_after_no_new_items,
        "reached_end_confirmations": reached_end_confirmations,
        "warmup_scroll_rounds": warmup_scroll_rounds,
        "max_scroll": max_scroll,
        "stop_reason": stop_reason,
    }
    return preview
