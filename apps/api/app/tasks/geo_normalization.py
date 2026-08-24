from __future__ import annotations

import logging

from app.celery_app import celery_app
from app.geo.normalization import NORMALIZER_VERSION, run_geo_normalization_for_content_ids

logger = logging.getLogger(__name__)

GEO_NORMALIZATION_TASK_RETRY_OPTIONS = {
    "autoretry_for": (Exception,),
    "retry_kwargs": {"max_retries": 3},
    "retry_backoff": True,
    "retry_jitter": True,
}


def enqueue_geo_normalization(content_ids: list[int]) -> str | None:
    unique_content_ids = sorted({int(content_id) for content_id in content_ids if int(content_id) > 0})
    if not unique_content_ids:
        return None
    task = normalize_content_geo_task.delay(unique_content_ids, NORMALIZER_VERSION)
    return str(task.id)


@celery_app.task(
    bind=True,
    name="app.tasks.geo_normalization.normalize_content_geo",
    **GEO_NORMALIZATION_TASK_RETRY_OPTIONS,
)
def normalize_content_geo_task(
    self,
    content_ids: list[int],
    normalizer_version: str = NORMALIZER_VERSION,
) -> dict[str, object]:
    retry_count = int(getattr(self.request, "retries", 0) or 0)
    logger.warning(
        "Geo normalization task started: content_ids=%s normalizer_version=%s retry_count=%s",
        content_ids,
        normalizer_version,
        retry_count,
    )
    summary = run_geo_normalization_for_content_ids(
        content_ids,
        normalizer_version=normalizer_version,
    )
    payload = {
        "selected": summary.selected,
        "processed": summary.processed,
        "saved": summary.saved,
        "skipped": summary.skipped,
        "failed": summary.failed,
        "dry_run": summary.dry_run,
        "normalizer_version": normalizer_version,
    }
    logger.warning("Geo normalization task finished: result=%s", payload)
    return payload
