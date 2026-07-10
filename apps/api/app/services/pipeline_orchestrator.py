"""Compatibility facade for pipeline orchestration helpers."""

from app.repositories.content_repository import list_content_urls
from app.services.pipeline.execution import (
    DEFAULT_INCREMENTAL_EXISTING_LIMIT,
    continue_full_pipeline_once,
    execute_discover_once,
    execute_full_pipeline_once,
    submit_full_pipeline_once,
)


def _discover_execution_options(payload, target, *, target_account_id):
    crawl_settings = payload.crawl_settings
    if target.last_crawled_at is None:
        return {
            "max_scroll": crawl_settings.max_scroll,
            "max_posts": payload.initial_limits.max_posts,
            "stop_after_no_new_items": crawl_settings.stop_after_no_new_items,
            "min_delay": crawl_settings.min_delay,
            "max_delay": crawl_settings.max_delay,
        }

    execution_options = {
        "max_scroll": crawl_settings.max_scroll,
        "max_new_posts": payload.incremental_limits.max_posts,
        "stop_after_existing_items": DEFAULT_INCREMENTAL_EXISTING_LIMIT,
        "stop_after_no_new_items": crawl_settings.stop_after_no_new_items,
        "min_delay": crawl_settings.min_delay,
        "max_delay": crawl_settings.max_delay,
    }
    if target_account_id is not None:
        execution_options["known_post_urls"] = list_content_urls(
            payload.platform,
            target_account_id=target_account_id,
        )
    return execution_options


def _followup_content_limit(processed_count):
    if processed_count is None or processed_count <= 0:
        return 0
    return processed_count
