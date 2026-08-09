from __future__ import annotations

import asyncio
import logging
from datetime import UTC, datetime
from uuid import uuid4

from app.features.pipeline.repository import pipeline_store
from app.features.pipeline.schemas import PipelineActionRequest
from app.features.shared.platforms import PlatformName
from app.repositories.platform_repository import list_social_platforms
from app.services.pipeline.execution import payload_for_target, resolve_targets, submit_full_pipeline_once

logger = logging.getLogger(__name__)


def run_due_auto_pipelines_once() -> None:
    for platform_item in list_social_platforms(active_only=True):
        run_due_auto_pipeline_for_platform(platform_item.name)


def run_due_auto_pipeline_for_platform(platform: PlatformName) -> bool:
    from app.tasks.pipeline import enqueue_scheduled_full_pipeline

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

    active_target_ids = set(
        pipeline_store.list_active_target_execution_ids(
            platform,
            job_type="full_pipeline",
            target_account_ids=[target.id for target in targets],
        )
    )
    targets = [target for target in targets if target.id not in active_target_ids]
    if not targets:
        pipeline_store.finish_auto_run(
            platform,
            message="Scheduled run dilewati karena semua target yang dipilih masih queued atau running.",
        )
        return False

    cycle_id = uuid4()
    queued_items: list[tuple[object, object, PipelineActionRequest]] = []
    for target in targets:
        if pipeline_store.get_status(platform).mode != "auto_running":
            break
        target_payload = payload_for_target(payload, target.id)
        summary = submit_full_pipeline_once(
            target_payload,
            cycle_id=cycle_id,
            execution_type="scheduled",
            mark_manual_activity=False,
        )
        queued_items.append((summary, target, target_payload))

    dispatched = 0
    for summary, target, target_payload in queued_items:
        try:
            enqueue_scheduled_full_pipeline(
                target_payload,
                execution_id=str(summary.job_id),
                started_at=summary.started_at,
                cycle_id=str(cycle_id),
            )
            dispatched += 1
        except Exception as exc:  # pragma: no cover - defensive logging around scheduler loop
            logger.exception(
                "Scheduled auto pipeline dispatch failed for platform=%s target_id=%s",
                platform,
                target.id,
            )
            pipeline_store.finish_auto_run(
                platform,
                message=(
                    "Scheduled run gagal dispatch "
                    f"pada target {target.username}: {exc}"
                ),
            )
            continue

    completed_at = datetime.now(UTC).isoformat()
    pipeline_store.finish_auto_run(
        platform,
        message=(
            f"Scheduled run dispatched {dispatched} target(s) pada {completed_at}."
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
