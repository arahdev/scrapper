from __future__ import annotations

import logging
from typing import Any

from app.celery_app import celery_app
from app.config import settings
from app.features.issue_detection.schemas import IssueClusterGenerateRequest, IssueDetectionRunRequest, IssuePipelineStep
from app.features.issue_detection.service import (
    IssueDetectionError,
    assign_existing_issues,
    cluster_pending_contents,
    generate_issues,
    generate_cluster_preview_issues,
    generate_pending_embeddings,
    run_cluster_preview_pipeline,
    run_issue_detection_pipeline,
    update_issue_lifecycle,
)
from app.repositories.issue_detection_repository import (
    create_issue_detection_job,
    mark_issue_detection_job_failed,
    mark_issue_detection_job_succeeded,
)

logger = logging.getLogger(__name__)


def enqueue_issue_detection(step: IssuePipelineStep, payload: IssueDetectionRunRequest) -> str:
    task = run_issue_detection_step_task.delay(step, payload.model_dump(mode="json"))
    return str(task.id)


ISSUE_TASK_RETRY_OPTIONS = {
    "autoretry_for": (Exception,),
    "dont_autoretry_for": (IssueDetectionError,),
    "retry_kwargs": {"max_retries": settings.issue_detection_max_retries},
    "retry_backoff": True,
    "retry_jitter": True,
}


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
        elif step == "run_issue_detection_pipeline":
            result = run_issue_detection_pipeline(request, job_id=job_id)
        elif step == "run_cluster_preview_pipeline":
            result = run_cluster_preview_pipeline(request, job_id=job_id)
        elif step == "update_issue_lifecycle":
            result = update_issue_lifecycle(request)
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


@celery_app.task(bind=True, name="app.tasks.issue_detection.update_issue_lifecycle", **ISSUE_TASK_RETRY_OPTIONS)
def update_issue_lifecycle_task(self, payload: dict[str, object] | None = None) -> dict[str, object]:
    return _run_tracked_step(self, "update_issue_lifecycle", payload or {})


@celery_app.task(bind=True, name="app.tasks.issue_detection.run_step", **ISSUE_TASK_RETRY_OPTIONS)
def run_issue_detection_step_task(self, step: IssuePipelineStep, payload: dict[str, object]) -> dict[str, object]:
    return _run_tracked_step(self, step, payload)
