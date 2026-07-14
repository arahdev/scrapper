from __future__ import annotations

from datetime import datetime

from app.celery_app import celery_app
from app.clients.worker_client import (
    describe_worker_endpoint,
    pick_platform_job_worker,
    reset_worker_url_override,
    set_worker_url_override,
)
from app.features.pipeline.schemas import PipelineActionRequest
from app.services.pipeline.execution import continue_discover_once, continue_full_pipeline_once, execute_scheduled_full_pipeline
from app.services.pipeline.scheduler import run_due_auto_pipelines_once


def enqueue_discover_once(
    payload: PipelineActionRequest,
    *,
    execution_id: str,
    started_at: datetime,
    worker_url: str | None = None,
) -> None:
    continue_discover_once_task.delay(
        payload.model_dump(mode="json"),
        execution_id,
        started_at.isoformat(),
        worker_url,
    )


def enqueue_continue_full_pipeline(
    payload: PipelineActionRequest,
    *,
    execution_id: str,
    started_at: datetime,
    worker_url: str | None = None,
) -> None:
    continue_full_pipeline_once_task.delay(
        payload.model_dump(mode="json"),
        execution_id,
        started_at.isoformat(),
        worker_url,
    )


def enqueue_scheduled_full_pipeline(
    payload: PipelineActionRequest,
    *,
    worker_url: str | None = None,
) -> None:
    continue_scheduled_full_pipeline_task.delay(
        payload.model_dump(mode="json"),
        worker_url,
    )


@celery_app.task(name="app.tasks.pipeline.continue_discover_once")
def continue_discover_once_task(
    payload: dict[str, object],
    execution_id: str,
    started_at: str,
    worker_url: str | None = None,
) -> None:
    request_payload = PipelineActionRequest.model_validate(payload)
    if worker_url is None:
        worker_url, assigned_worker = pick_platform_job_worker(request_payload.platform)
    else:
        assigned_worker = describe_worker_endpoint(worker_url)
    token = set_worker_url_override(worker_url) if worker_url else None
    try:
        continue_discover_once(
            request_payload,
            execution_id,
            datetime.fromisoformat(started_at),
            assigned_worker=assigned_worker,
        )
    finally:
        if token is not None:
            reset_worker_url_override(token)


@celery_app.task(name="app.tasks.pipeline.continue_full_pipeline_once")
def continue_full_pipeline_once_task(
    payload: dict[str, object],
    execution_id: str,
    started_at: str,
    worker_url: str | None = None,
) -> None:
    request_payload = PipelineActionRequest.model_validate(payload)
    if worker_url is None:
        worker_url, assigned_worker = pick_platform_job_worker(request_payload.platform)
    else:
        assigned_worker = describe_worker_endpoint(worker_url)
    token = set_worker_url_override(worker_url) if worker_url else None
    try:
        continue_full_pipeline_once(
            request_payload,
            execution_id,
            datetime.fromisoformat(started_at),
            assigned_worker=assigned_worker,
        )
    finally:
        if token is not None:
            reset_worker_url_override(token)


@celery_app.task(name="app.tasks.pipeline.continue_scheduled_full_pipeline")
def continue_scheduled_full_pipeline_task(
    payload: dict[str, object],
    worker_url: str | None = None,
) -> None:
    request_payload = PipelineActionRequest.model_validate(payload)
    if worker_url is None:
        worker_url, assigned_worker = pick_platform_job_worker(request_payload.platform)
    else:
        assigned_worker = describe_worker_endpoint(worker_url)
    token = set_worker_url_override(worker_url) if worker_url else None
    try:
        execute_scheduled_full_pipeline(
            request_payload,
            assigned_worker=assigned_worker,
        )
    finally:
        if token is not None:
            reset_worker_url_override(token)


@celery_app.task(name="app.tasks.pipeline.dispatch_due_auto_pipelines")
def dispatch_due_auto_pipelines() -> None:
    run_due_auto_pipelines_once()
