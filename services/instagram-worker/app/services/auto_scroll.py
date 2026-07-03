from collections.abc import Callable
from typing import Any

from app.services.comment_scroll import run_comment_scroll_loop
from app.services.post_scroll import run_post_scroll_loop


def run_auto_scroll_loop(
    initial_preview: dict[str, Any],
    execution_options: dict[str, Any] | None,
    *,
    extraction_mode: str,
    should_stop: Callable[[], bool] | None = None,
) -> dict[str, Any]:
    if extraction_mode == "post":
        return run_post_scroll_loop(
            initial_preview,
            execution_options,
            should_stop=should_stop,
        )
    if extraction_mode == "comment":
        options = {
            **(execution_options or {}),
            "auto_scroll_comments": True,
        }
        return run_comment_scroll_loop(
            initial_preview,
            options,
            should_stop=should_stop,
        )
    return initial_preview
