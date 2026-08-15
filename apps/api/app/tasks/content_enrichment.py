from __future__ import annotations

import logging
from datetime import UTC, datetime
from uuid import UUID

from app.celery_app import celery_app
from app.features.content_enrichment.schemas import ContentEnrichmentRunRequest
from app.features.content_enrichment.service import GLOBAL_JOB_BATCH_SIZE, run_content_enrichment, run_content_enrichment_full_batches
from app.features.pipeline.schemas import PipelineStageProgress
from app.repositories.pipeline_repository import pipeline_store
from app.services.pipeline.helpers import format_duration, stage4_progress

logger = logging.getLogger(__name__)


def enqueue_content_enrichment(payload: ContentEnrichmentRunRequest) -> str:
    task = run_content_enrichment_task.delay(payload.model_dump(mode="json"))
    return str(task.id)


def enqueue_pipeline_content_enrichment(*, platform: str, cycle_id: str, job_id: str) -> str:
    task = run_pipeline_content_enrichment_task.delay(platform, cycle_id, job_id)
    return str(task.id)


@celery_app.task(name="app.tasks.content_enrichment.run_content_enrichment")
def run_content_enrichment_task(
    payload: dict[str, object],
) -> dict[str, object]:
    request_payload = ContentEnrichmentRunRequest.model_validate(payload)
    result = run_content_enrichment(request_payload)
    return result.model_dump(mode="json")


@celery_app.task(name="app.tasks.content_enrichment.run_pipeline_content_enrichment")
def run_pipeline_content_enrichment_task(
    platform: str,
    cycle_id: str,
    job_id: str,
) -> dict[str, object]:
    started_at = datetime.now(UTC)
    empty_progress = PipelineStageProgress(
        job_4=stage4_progress(
            batch_size=GLOBAL_JOB_BATCH_SIZE,
            batches_completed=0,
            processed=0,
            enriched=0,
            skipped=0,
            failed=0,
        )
    )
    pipeline_store.update_content_enrichment_execution(
        job_id=UUID(job_id),
        status="running",
        stage_progress=empty_progress,
        processed=0,
        failed=0,
    )
    try:
        result = run_content_enrichment_full_batches(platform)
    except Exception as exc:
        finished_at = datetime.now(UTC)
        failed_progress = PipelineStageProgress(
            job_4=stage4_progress(
                batch_size=GLOBAL_JOB_BATCH_SIZE,
                batches_completed=0,
                processed=0,
                enriched=0,
                skipped=0,
                failed=1,
            )
        )
        pipeline_store.update_content_enrichment_execution(
            job_id=UUID(job_id),
            status="failed",
            stage_progress=failed_progress,
            processed=0,
            failed=1,
            error_message=str(exc),
            finished_at=finished_at,
            duration=format_duration(started_at, finished_at),
        )
        raise

    finished_at = datetime.now(UTC)
    progress = PipelineStageProgress(
        job_4=stage4_progress(
            candidates_found=result.candidates_found,
            processable_candidates=result.processable_candidates,
            deferred_candidates=result.deferred_candidates,
            batch_size=GLOBAL_JOB_BATCH_SIZE,
            total_batches=result.requested_batches,
            batches_completed=min(result.requested_batches, result.batches_started),
            processed=result.processed,
            enriched=result.enriched,
            skipped=result.skipped,
            failed=result.failed,
        )
    )
    pipeline_store.update_content_enrichment_execution(
        job_id=UUID(job_id),
        status="succeeded",
        stage_progress=progress,
        processed=result.processed,
        failed=result.failed,
        error_message=None,
        finished_at=finished_at,
        duration=format_duration(started_at, finished_at),
    )
    try:
        from app.services.pipeline.execution import try_finalize_issue_detection_cycle

        try_finalize_issue_detection_cycle(UUID(cycle_id), platform)
    except Exception:
        logger.exception(
            "Pipeline issue detection dispatch failed after content enrichment success: cycle_id=%s job_id=%s platform=%s",
            cycle_id,
            job_id,
            platform,
        )
    return {
        "cycle_id": cycle_id,
        "job_id": job_id,
        **result.model_dump(mode="json"),
    }
