from __future__ import annotations

import logging

from app.celery_app import celery_app
from app.config import settings
from app.features.issue_detection.schemas import IssueDetectionRunRequest, IssuePipelineStep
from app.features.issue_detection.service import (
    assign_existing_issues,
    cluster_pending_contents,
    generate_issues,
    generate_pending_embeddings,
    run_issue_detection_pipeline,
    update_issue_lifecycle,
)

logger = logging.getLogger(__name__)


def enqueue_issue_detection(step: IssuePipelineStep, payload: IssueDetectionRunRequest) -> str:
    task = run_issue_detection_step_task.delay(step, payload.model_dump(mode="json"))
    return str(task.id)


ISSUE_TASK_RETRY_OPTIONS = {
    "autoretry_for": (Exception,),
    "retry_kwargs": {"max_retries": settings.issue_detection_max_retries},
    "retry_backoff": True,
    "retry_jitter": True,
}


@celery_app.task(name="app.tasks.issue_detection.generate_pending_embeddings", **ISSUE_TASK_RETRY_OPTIONS)
def generate_pending_embeddings_task(payload: dict[str, object]) -> dict[str, object]:
    result = generate_pending_embeddings(IssueDetectionRunRequest.model_validate(payload))
    return result.model_dump(mode="json")


@celery_app.task(name="app.tasks.issue_detection.assign_existing_issues", **ISSUE_TASK_RETRY_OPTIONS)
def assign_existing_issues_task(payload: dict[str, object]) -> dict[str, object]:
    result = assign_existing_issues(IssueDetectionRunRequest.model_validate(payload))
    return result.model_dump(mode="json")


@celery_app.task(name="app.tasks.issue_detection.cluster_pending_contents", **ISSUE_TASK_RETRY_OPTIONS)
def cluster_pending_contents_task(payload: dict[str, object]) -> dict[str, object]:
    result = cluster_pending_contents(IssueDetectionRunRequest.model_validate(payload))
    return result.model_dump(mode="json")


@celery_app.task(name="app.tasks.issue_detection.generate_issues", **ISSUE_TASK_RETRY_OPTIONS)
def generate_issues_task(payload: dict[str, object]) -> dict[str, object]:
    result = generate_issues(IssueDetectionRunRequest.model_validate(payload))
    return result.model_dump(mode="json")


@celery_app.task(name="app.tasks.issue_detection.run_issue_detection_pipeline", **ISSUE_TASK_RETRY_OPTIONS)
def run_issue_detection_pipeline_task(payload: dict[str, object]) -> dict[str, object]:
    result = run_issue_detection_pipeline(IssueDetectionRunRequest.model_validate(payload))
    return result.model_dump(mode="json")


@celery_app.task(name="app.tasks.issue_detection.update_issue_lifecycle", **ISSUE_TASK_RETRY_OPTIONS)
def update_issue_lifecycle_task(payload: dict[str, object] | None = None) -> dict[str, object]:
    request = IssueDetectionRunRequest.model_validate(payload or {})
    result = update_issue_lifecycle(request)
    return result.model_dump(mode="json")


@celery_app.task(name="app.tasks.issue_detection.run_step", **ISSUE_TASK_RETRY_OPTIONS)
def run_issue_detection_step_task(step: IssuePipelineStep, payload: dict[str, object]) -> dict[str, object]:
    request = IssueDetectionRunRequest.model_validate(payload)
    logger.warning(
        "Issue detection task started: step=%s platform=%s batch_size=%s force_reprocess=%s",
        step,
        request.platform,
        request.batch_size,
        request.force_reprocess,
    )
    handlers = {
        "generate_pending_embeddings": generate_pending_embeddings,
        "assign_existing_issues": assign_existing_issues,
        "cluster_pending_contents": cluster_pending_contents,
        "generate_issues": generate_issues,
        "run_issue_detection_pipeline": run_issue_detection_pipeline,
        "update_issue_lifecycle": update_issue_lifecycle,
    }
    result = handlers[step](request)
    logger.warning(
        "Issue detection task finished: step=%s result=%s",
        step,
        result.model_dump(mode="json"),
    )
    return result.model_dump(mode="json")
