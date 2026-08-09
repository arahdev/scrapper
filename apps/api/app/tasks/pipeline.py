from __future__ import annotations

from datetime import datetime
from uuid import UUID, uuid4

from app.celery_app import celery_app
from app.clients.worker_client import (
    describe_worker_endpoint,
    reset_worker_url_override,
    set_worker_url_override,
)
from app.features.pipeline.schemas import PipelineActionRequest
from app.services.pipeline.execution import continue_discover_once, continue_full_pipeline_once, execute_scheduled_full_pipeline
from app.services.pipeline.scheduler import run_due_auto_pipelines_once
from app.services.worker_reservations import claim_worker_reservation, release_worker_reservation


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
    cycle_id: str | None = None,
    execution_type: str = "manual_once",
) -> None:
    continue_full_pipeline_once_task.delay(
        payload.model_dump(mode="json"),
        execution_id,
        started_at.isoformat(),
        worker_url,
        cycle_id,
        execution_type,
    )


def enqueue_scheduled_full_pipeline(
    payload: PipelineActionRequest,
    *,
    execution_id: str,
    started_at: datetime,
    cycle_id: str,
    worker_url: str | None = None,
) -> None:
    continue_full_pipeline_once_task.delay(
        payload.model_dump(mode="json"),
        execution_id,
        started_at.isoformat(),
        worker_url,
        cycle_id,
        "scheduled",
    )


@celery_app.task(bind=True, name="app.tasks.pipeline.continue_discover_once")
def continue_discover_once_task(
    self,
    payload: dict[str, object],
    execution_id: str,
    started_at: str,
    worker_url: str | None = None,
) -> None:
    request_payload = PipelineActionRequest.model_validate(payload)
    reservation_key = f"pipeline-execution:{execution_id}"
    worker_url, assigned_worker = claim_worker_reservation(request_payload.platform, reservation_key)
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
        release_worker_reservation(request_payload.platform, reservation_key)


@celery_app.task(bind=True, name="app.tasks.pipeline.continue_full_pipeline_once")
def continue_full_pipeline_once_task(
    self,
    payload: dict[str, object],
    execution_id: str,
    started_at: str,
    worker_url: str | None = None,
    cycle_id: str | None = None,
    execution_type: str = "manual_once",
) -> None:
    request_payload = PipelineActionRequest.model_validate(payload)
    reservation_key = f"pipeline-execution:{execution_id}"
    worker_url, assigned_worker = claim_worker_reservation(request_payload.platform, reservation_key)
    token = set_worker_url_override(worker_url) if worker_url else None
    try:
        continue_full_pipeline_once(
            request_payload,
            execution_id,
            datetime.fromisoformat(started_at),
            assigned_worker=assigned_worker,
            cycle_id=UUID(cycle_id) if cycle_id else None,
            execution_type=execution_type,
            mark_manual_activity=execution_type != "scheduled",
        )
    finally:
        if token is not None:
            reset_worker_url_override(token)
        release_worker_reservation(request_payload.platform, reservation_key)


@celery_app.task(bind=True, name="app.tasks.pipeline.continue_scheduled_full_pipeline")
def continue_scheduled_full_pipeline_task(
    self,
    payload: dict[str, object],
    worker_url: str | None = None,
) -> None:
    request_payload = PipelineActionRequest.model_validate(payload)
    reservation_key = f"scheduled-task:{self.request.id or uuid4()}"
    worker_url, assigned_worker = claim_worker_reservation(request_payload.platform, reservation_key)
    token = set_worker_url_override(worker_url) if worker_url else None
    try:
        execute_scheduled_full_pipeline(
            request_payload,
            assigned_worker=assigned_worker,
        )
    finally:
        if token is not None:
            reset_worker_url_override(token)
        release_worker_reservation(request_payload.platform, reservation_key)


@celery_app.task(name="app.tasks.pipeline.dispatch_due_auto_pipelines")
def dispatch_due_auto_pipelines() -> None:
    run_due_auto_pipelines_once()
