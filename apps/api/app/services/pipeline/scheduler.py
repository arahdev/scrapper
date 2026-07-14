from __future__ import annotations

import asyncio
import logging
from datetime import UTC, datetime

from app.features.pipeline.repository import pipeline_store
from app.features.pipeline.schemas import PipelineActionRequest
from app.features.shared.platforms import PlatformName
from app.repositories.platform_repository import list_social_platforms
from app.services.pipeline.execution import execute_scheduled_full_pipeline, payload_for_target, resolve_targets

logger = logging.getLogger(__name__)


def run_due_auto_pipelines_once() -> None:
    for platform_item in list_social_platforms(active_only=True):
        run_due_auto_pipeline_for_platform(platform_item.name)


def run_due_auto_pipeline_for_platform(platform: PlatformName) -> bool:
    if pipeline_store.has_running_execution(platform, job_type="full_pipeline"):
        return False

    claimed_run = pipeline_store.claim_due_auto_run(platform)
    if claimed_run is None:
        return False

    _, payload = claimed_run
    targets = resolve_targets(payload)
    if not targets:
        pipeline_store.finish_auto_run(
            platform,
            message="Scheduled run dilewati karena tidak ada target account yang dipilih.",
        )
        return False

    succeeded = 0
    failed = 0
    for target in targets:
        if pipeline_store.get_status(platform).mode != "auto_running":
            break
        target_payload = payload_for_target(payload, target.id)
        try:
            summary = execute_scheduled_full_pipeline(target_payload)
        except Exception as exc:  # pragma: no cover - defensive logging around scheduler loop
            failed += 1
            logger.exception(
                "Scheduled auto pipeline failed for platform=%s target_id=%s",
                platform,
                target.id,
            )
            pipeline_store.finish_auto_run(
                platform,
                message=(
                    "Scheduled run selesai dengan error infrastruktur "
                    f"pada target {target.username}: {exc}"
                ),
            )
            continue

        if summary.status == "succeeded":
            succeeded += 1
        else:
            failed += 1

    completed_at = datetime.now(UTC).isoformat()
    pipeline_store.finish_auto_run(
        platform,
        message=(
            f"Scheduled run selesai {completed_at}. "
            f"Targets berhasil: {succeeded}, gagal: {failed}."
        ),
    )
    return True


async def auto_pipeline_scheduler_loop(stop_event: asyncio.Event, *, poll_seconds: int) -> None:
    while not stop_event.is_set():
        try:
            await asyncio.to_thread(run_due_auto_pipelines_once)
        except Exception:  # pragma: no cover - keep scheduler alive on unexpected loop errors
            logger.exception("Auto pipeline scheduler loop failed")

        try:
            await asyncio.wait_for(stop_event.wait(), timeout=poll_seconds)
        except TimeoutError:
            continue
