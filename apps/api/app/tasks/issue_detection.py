from __future__ import annotations

import logging
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from app.celery_app import celery_app
from app.config import settings
from app.features.issue_detection.schemas import IssueClusterGenerateRequest, IssueDetectionRunRequest, IssuePipelineStep
from app.features.pipeline.schemas import PipelineStageProgress
from app.features.issue_detection.service import (
    IssueDetectionError,
    assign_existing_issues,
    cluster_pending_contents,
    generate_issues,
    generate_cluster_preview_issues,
    generate_pending_embeddings,
    merge_issue_backfill,
    refresh_issue_metrics,
    run_cluster_preview_pipeline,
    run_issue_detection_pipeline,
    update_issue_lifecycle,
)
from app.repositories.issue_detection_repository import (
    create_issue_detection_job,
    mark_issue_detection_job_failed,
    mark_issue_detection_job_succeeded,
)
from app.repositories.pipeline_repository import pipeline_store
from app.services.pipeline.helpers import format_duration, stage5_progress, stage7_progress

logger = logging.getLogger(__name__)


def enqueue_issue_detection(step: IssuePipelineStep, payload: IssueDetectionRunRequest) -> str:
    task = run_issue_detection_step_task.delay(step, payload.model_dump(mode="json"))
    return str(task.id)


def enqueue_pipeline_issue_detection(*, platform: str, cycle_id: str, job_id: str) -> str:
    task = run_pipeline_issue_detection_task.delay(platform, cycle_id, job_id)
    return str(task.id)


def enqueue_pipeline_issue_metrics_refresh(*, platform: str, cycle_id: str, job_id: str) -> str:
    task = run_pipeline_issue_metrics_refresh_task.delay(platform, cycle_id, job_id)
    return str(task.id)


ISSUE_TASK_RETRY_OPTIONS = {
    "autoretry_for": (Exception,),
    "dont_autoretry_for": (IssueDetectionError,),
    "retry_kwargs": {"max_retries": settings.issue_detection_max_retries},
    "retry_backoff": True,
    "retry_jitter": True,
}


def _pipeline_issue_detection_request(platform: str) -> IssueDetectionRunRequest:
    return IssueDetectionRunRequest(
        platform=platform,
        batch_size=settings.pipeline_issue_detection_batch_size,
        force_reprocess=settings.pipeline_issue_detection_force_reprocess,
        backfill_mode=settings.pipeline_issue_detection_backfill_mode,
    )


def _pipeline_stage5_progress(result: dict[str, object], *, batch_size: int) -> PipelineStageProgress:
    rejected_clusters = result.get("rejected_clusters")
    return PipelineStageProgress(
        job_5=stage5_progress(
            batch_size=batch_size,
            processed=int(result.get("processed") or 0),
            assigned=int(result.get("assigned") or 0),
            pending=int(result.get("pending") or 0),
            low_confidence=int(result.get("low_confidence") or 0),
            clusters=int(result.get("clusters") or 0),
            issues_created=int(result.get("issues_created") or 0),
            issues_updated=int(result.get("issues_updated") or 0),
            rejected_clusters=(
                len(rejected_clusters)
                if isinstance(rejected_clusters, list)
                else int(rejected_clusters or 0)
            ),
            failed=int(result.get("failed") or 0),
        )
    )


def _run_tracked_step(task: Any, step: IssuePipelineStep, payload: dict[str, object]) -> dict[str, object]:
    request = (
        IssueClusterGenerateRequest.model_validate(payload)
        if step == "generate_cluster_preview_issues"
        else IssueDetectionRunRequest.model_validate(payload)
    )
    job_id = create_issue_detection_job(
        celery_task_id=str(getattr(task.request, "id", "") or "") or None,
        platform=request.platform,
        step=step,
        payload=request.model_dump(mode="json"),
        retry_count=int(getattr(task.request, "retries", 0) or 0),
    )
    logger.warning(
        "Issue detection task started: job_id=%s step=%s platform=%s batch_size=%s force_reprocess=%s backfill_mode=%s retry_count=%s",
        job_id,
        step,
        request.platform,
        request.batch_size,
        request.force_reprocess,
        request.backfill_mode,
        int(getattr(task.request, "retries", 0) or 0),
    )
    try:
        if step == "generate_pending_embeddings":
            result = generate_pending_embeddings(request)
        elif step == "assign_existing_issues":
            result = assign_existing_issues(request)
        elif step == "cluster_pending_contents":
            result = cluster_pending_contents(request)
        elif step == "generate_issues":
            result = generate_issues(request, job_id=job_id)
        elif step == "generate_cluster_preview_issues":
            result = generate_cluster_preview_issues(request, job_id=job_id)
        elif step == "merge_issue_backfill":
            result = merge_issue_backfill(request)
        elif step == "run_issue_detection_pipeline":
            result = run_issue_detection_pipeline(request, job_id=job_id)
        elif step == "run_cluster_preview_pipeline":
            result = run_cluster_preview_pipeline(request, job_id=job_id)
        elif step == "update_issue_lifecycle":
            result = update_issue_lifecycle(request)
        elif step == "issue_metrics_refresh":
            result = refresh_issue_metrics(request)
        else:
            raise IssueDetectionError(f"Unknown issue detection step: {step}")
    except Exception as exc:
        retry_count = int(getattr(task.request, "retries", 0) or 0)
        will_retry = not isinstance(exc, IssueDetectionError) and retry_count < settings.issue_detection_max_retries
        mark_issue_detection_job_failed(
            job_id=job_id,
            error_message=str(exc),
            retry_count=retry_count,
            will_retry=will_retry,
        )
        logger.exception(
            "Issue detection task failed: job_id=%s step=%s retry_count=%s will_retry=%s",
            job_id,
            step,
            retry_count,
            will_retry,
        )
        raise

    dumped = result.model_dump(mode="json")
    mark_issue_detection_job_succeeded(job_id=job_id, result=dumped)
    logger.warning("Issue detection task finished: job_id=%s step=%s result=%s", job_id, step, dumped)
    return dumped


def _pipeline_stage7_progress(result: dict[str, object]) -> PipelineStageProgress:
    raw_calculated_at = result.get("metrics_calculated_at")
    calculated_at = datetime.fromisoformat(raw_calculated_at) if isinstance(raw_calculated_at, str) else None
    return PipelineStageProgress(
        job_7=stage7_progress(
            processed_issues=int(result.get("processed_issues") or result.get("issues_updated") or 0),
            skipped=int(result.get("skipped") or 0),
            failed=int(result.get("failed") or 0),
            metrics_calculated_at=calculated_at,
        )
    )


@celery_app.task(bind=True, name="app.tasks.issue_detection.generate_pending_embeddings", **ISSUE_TASK_RETRY_OPTIONS)
def generate_pending_embeddings_task(self, payload: dict[str, object]) -> dict[str, object]:
    return _run_tracked_step(self, "generate_pending_embeddings", payload)


@celery_app.task(bind=True, name="app.tasks.issue_detection.assign_existing_issues", **ISSUE_TASK_RETRY_OPTIONS)
def assign_existing_issues_task(self, payload: dict[str, object]) -> dict[str, object]:
    return _run_tracked_step(self, "assign_existing_issues", payload)


@celery_app.task(bind=True, name="app.tasks.issue_detection.cluster_pending_contents", **ISSUE_TASK_RETRY_OPTIONS)
def cluster_pending_contents_task(self, payload: dict[str, object]) -> dict[str, object]:
    return _run_tracked_step(self, "cluster_pending_contents", payload)


@celery_app.task(bind=True, name="app.tasks.issue_detection.generate_issues", **ISSUE_TASK_RETRY_OPTIONS)
def generate_issues_task(self, payload: dict[str, object]) -> dict[str, object]:
    return _run_tracked_step(self, "generate_issues", payload)


@celery_app.task(bind=True, name="app.tasks.issue_detection.run_issue_detection_pipeline", **ISSUE_TASK_RETRY_OPTIONS)
def run_issue_detection_pipeline_task(self, payload: dict[str, object]) -> dict[str, object]:
    return _run_tracked_step(self, "run_issue_detection_pipeline", payload)


@celery_app.task(bind=True, name="app.tasks.issue_detection.merge_issue_backfill", **ISSUE_TASK_RETRY_OPTIONS)
def merge_issue_backfill_task(self, payload: dict[str, object]) -> dict[str, object]:
    return _run_tracked_step(self, "merge_issue_backfill", payload)


@celery_app.task(bind=True, name="app.tasks.issue_detection.run_pipeline_issue_detection", **ISSUE_TASK_RETRY_OPTIONS)
def run_pipeline_issue_detection_task(self, platform: str, cycle_id: str, job_id: str) -> dict[str, object]:
    started_at = datetime.now(UTC)
    request = _pipeline_issue_detection_request(platform)
    running_progress = PipelineStageProgress(
        job_5=stage5_progress(
            batch_size=request.batch_size,
            processed=0,
            failed=0,
        )
    )
    pipeline_store.update_issue_detection_execution(
        job_id=UUID(job_id),
        status="running",
        stage_progress=running_progress,
        processed=0,
        failed=0,
    )
    try:
        result = _run_tracked_step(self, "run_issue_detection_pipeline", request.model_dump(mode="json"))
    except Exception as exc:
        retry_count = int(getattr(self.request, "retries", 0) or 0)
        will_retry = not isinstance(exc, IssueDetectionError) and retry_count < settings.issue_detection_max_retries
        finished_at = None if will_retry else datetime.now(UTC)
        pipeline_store.update_issue_detection_execution(
            job_id=UUID(job_id),
            status="running" if will_retry else "failed",
            stage_progress=PipelineStageProgress(
                job_5=stage5_progress(
                    batch_size=request.batch_size,
                    processed=0,
                    failed=0 if will_retry else 1,
                )
            ),
            processed=0,
            failed=0 if will_retry else 1,
            error_message=None if will_retry else str(exc),
            finished_at=finished_at,
            duration=format_duration(started_at, finished_at) if finished_at is not None else None,
        )
        raise

    finished_at = datetime.now(UTC)
    progress = _pipeline_stage5_progress(result, batch_size=request.batch_size)
    pipeline_store.update_issue_detection_execution(
        job_id=UUID(job_id),
        status="succeeded",
        stage_progress=progress,
        processed=int(result.get("processed") or 0),
        failed=int(result.get("failed") or 0),
        error_message=None,
        finished_at=finished_at,
        duration=format_duration(started_at, finished_at),
    )
    try:
        from app.services.pipeline.execution import try_finalize_issue_metrics_cycle

        try_finalize_issue_metrics_cycle(UUID(cycle_id), platform)
    except Exception:
        logger.exception(
            "Pipeline issue metrics refresh dispatch failed after issue detection success: cycle_id=%s job_id=%s platform=%s",
            cycle_id,
            job_id,
            platform,
        )
    try:
        from app.services.pipeline.execution import try_finalize_comment_enrichment_cycle

        try_finalize_comment_enrichment_cycle(UUID(cycle_id), platform)
    except Exception:
        logger.exception(
            "Pipeline comment enrichment dispatch failed after issue detection success: cycle_id=%s job_id=%s platform=%s",
            cycle_id,
            job_id,
            platform,
        )
    return {
        "cycle_id": cycle_id,
        "job_id": job_id,
        **result,
    }


@celery_app.task(bind=True, name="app.tasks.issue_detection.run_pipeline_issue_metrics_refresh", **ISSUE_TASK_RETRY_OPTIONS)
def run_pipeline_issue_metrics_refresh_task(self, platform: str, cycle_id: str, job_id: str) -> dict[str, object]:
    started_at = datetime.now(UTC)
    request = IssueDetectionRunRequest(platform=platform)
    pipeline_store.update_issue_metrics_execution(
        job_id=UUID(job_id),
        status="running",
        stage_progress=PipelineStageProgress(job_7=stage7_progress(processed_issues=0, skipped=0, failed=0)),
        processed=0,
        failed=0,
    )
    try:
        result = _run_tracked_step(self, "issue_metrics_refresh", request.model_dump(mode="json"))
    except Exception as exc:
        retry_count = int(getattr(self.request, "retries", 0) or 0)
        will_retry = not isinstance(exc, IssueDetectionError) and retry_count < settings.issue_detection_max_retries
        finished_at = None if will_retry else datetime.now(UTC)
        pipeline_store.update_issue_metrics_execution(
            job_id=UUID(job_id),
            status="running" if will_retry else "failed",
            stage_progress=PipelineStageProgress(job_7=stage7_progress(processed_issues=0, skipped=0, failed=0 if will_retry else 1)),
            processed=0,
            failed=0 if will_retry else 1,
            error_message=None if will_retry else str(exc),
            finished_at=finished_at,
            duration=format_duration(started_at, finished_at) if finished_at is not None else None,
        )
        raise

    finished_at = datetime.now(UTC)
    skipped = int(result.get("skipped") or 0)
    processed = int(result.get("processed_issues") or result.get("issues_updated") or 0)
    pipeline_store.update_issue_metrics_execution(
        job_id=UUID(job_id),
        status="succeeded",
        stage_progress=_pipeline_stage7_progress(result),
        processed=processed,
        failed=0,
        error_message=None,
        finished_at=finished_at,
        duration=format_duration(started_at, finished_at),
    )
    return {
        "cycle_id": cycle_id,
        "job_id": job_id,
        "skipped": skipped,
        **result,
    }


@celery_app.task(bind=True, name="app.tasks.issue_detection.update_issue_lifecycle", **ISSUE_TASK_RETRY_OPTIONS)
def update_issue_lifecycle_task(self, payload: dict[str, object] | None = None) -> dict[str, object]:
    return _run_tracked_step(self, "update_issue_lifecycle", payload or {})


@celery_app.task(bind=True, name="app.tasks.issue_detection.run_step", **ISSUE_TASK_RETRY_OPTIONS)
def run_issue_detection_step_task(self, step: IssuePipelineStep, payload: dict[str, object]) -> dict[str, object]:
    result = _run_tracked_step(self, step, payload)
    if step == "run_issue_detection_pipeline":
        try:
            request = IssueDetectionRunRequest.model_validate(payload)
            enqueue_issue_detection("issue_metrics_refresh", request)
        except Exception:
            logger.exception("Manual issue metrics refresh dispatch failed after manual issue detection success.")
    return result
