from __future__ import annotations

import logging
from datetime import UTC, datetime
from uuid import UUID, uuid4

from app.celery_app import celery_app
from app.features.comment_enrichment.schemas import CommentEnrichmentRunRequest
from app.features.comment_enrichment.service import (
    default_comment_enrichment_request,
    fail_comment_enrichment_job,
    run_comment_enrichment,
)
from app.features.pipeline.schemas import PipelineStageProgress
from app.repositories.comment_enrichment_repository import (
    create_comment_enrichment_job,
    mark_comment_enrichment_job_failed,
)
from app.repositories.pipeline_repository import pipeline_store
from app.services.pipeline.helpers import format_duration, stage6_progress

logger = logging.getLogger(__name__)


def enqueue_comment_enrichment(
    payload: CommentEnrichmentRunRequest,
    *,
    retry_failed: bool = False,
) -> tuple[str, UUID]:
    job_id = uuid4()
    create_comment_enrichment_job(
        platform=payload.platform,
        run_mode="MANUAL",
        requested_steps=payload.steps,
        max_items=payload.max_items,
        force_reprocess=payload.force_reprocess,
        retry_failed=retry_failed,
        payload=payload.model_dump(mode="json"),
        job_id=job_id,
        celery_task_id=str(job_id),
    )
    try:
        task = run_comment_enrichment_task.apply_async(
            args=[payload.model_dump(mode="json"), str(job_id), retry_failed],
            task_id=str(job_id),
        )
    except Exception as exc:
        mark_comment_enrichment_job_failed(job_id=job_id, error_message=str(exc))
        raise
    return str(task.id), job_id


def enqueue_pipeline_comment_enrichment(*, platform: str, cycle_id: str, job_id: str) -> str:
    request = default_comment_enrichment_request(platform)
    comment_job_id = uuid4()
    create_comment_enrichment_job(
        platform=request.platform,
        run_mode="AUTO",
        requested_steps=request.steps,
        max_items=request.max_items,
        force_reprocess=False,
        retry_failed=False,
        payload=request.model_dump(mode="json"),
        job_id=comment_job_id,
        celery_task_id=str(comment_job_id),
    )
    try:
        task = run_pipeline_comment_enrichment_task.apply_async(
            args=[request.model_dump(mode="json"), cycle_id, job_id, str(comment_job_id)],
            task_id=str(comment_job_id),
        )
    except Exception as exc:
        mark_comment_enrichment_job_failed(job_id=comment_job_id, error_message=str(exc))
        raise
    return str(task.id)


@celery_app.task(name="app.tasks.comment_enrichment.run_comment_enrichment")
def run_comment_enrichment_task(
    payload: dict[str, object],
    job_id: str,
    retry_failed: bool = False,
) -> dict[str, object]:
    request_payload = CommentEnrichmentRunRequest.model_validate(payload)
    try:
        result = run_comment_enrichment(
            request_payload,
            run_mode="MANUAL",
            job_id=UUID(job_id),
            retry_failed=retry_failed,
        )
    except Exception as exc:
        fail_comment_enrichment_job(job_id=UUID(job_id), error_message=str(exc))
        raise
    return result.model_dump(mode="json")


@celery_app.task(name="app.tasks.comment_enrichment.run_pipeline_comment_enrichment")
def run_pipeline_comment_enrichment_task(
    payload: dict[str, object],
    cycle_id: str,
    pipeline_job_id: str,
    comment_job_id: str,
) -> dict[str, object]:
    request_payload = CommentEnrichmentRunRequest.model_validate(payload)
    started_at = datetime.now(UTC)
    pipeline_store.update_comment_enrichment_execution(
        job_id=UUID(pipeline_job_id),
        status="running",
        stage_progress=PipelineStageProgress(
            job_6=stage6_progress(
                selected=0,
                processed=0,
                failed=0,
                current_step="sentiment",
                run_mode="AUTO",
            )
        ),
        processed=0,
        failed=0,
    )
    try:
        result = run_comment_enrichment(
            request_payload,
            run_mode="AUTO",
            job_id=UUID(comment_job_id),
            retry_failed=False,
        )
    except Exception as exc:
        fail_comment_enrichment_job(job_id=UUID(comment_job_id), error_message=str(exc))
        finished_at = datetime.now(UTC)
        pipeline_store.update_comment_enrichment_execution(
            job_id=UUID(pipeline_job_id),
            status="failed",
            stage_progress=PipelineStageProgress(
                job_6=stage6_progress(
                    selected=0,
                    processed=0,
                    failed=1,
                    progress_percentage=0,
                    current_step="completed",
                    run_mode="AUTO",
                )
            ),
            processed=0,
            failed=1,
            error_message=str(exc),
            finished_at=finished_at,
            duration=format_duration(started_at, finished_at),
        )
        raise

    finished_at = datetime.now(UTC)
    pipeline_store.update_comment_enrichment_execution(
        job_id=UUID(pipeline_job_id),
        status="succeeded",
        stage_progress=PipelineStageProgress(
            job_6=stage6_progress(
                selected=result.selected,
                processed=result.processed,
                failed=result.failed,
                pending=result.pending,
                progress_percentage=result.progress_percentage,
                current_step=result.current_step,
                run_mode=result.run_mode,
            )
        ),
        processed=result.processed,
        failed=result.failed,
        error_message=None,
        finished_at=finished_at,
        duration=format_duration(started_at, finished_at),
    )
    return {
        "cycle_id": cycle_id,
        "job_id": pipeline_job_id,
        "comment_job_id": comment_job_id,
        **result.model_dump(mode="json"),
    }
