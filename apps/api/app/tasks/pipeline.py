from __future__ import annotations

from datetime import datetime

from app.celery_app import celery_app
from app.features.pipeline.schemas import PipelineActionRequest
from app.services.pipeline.execution import continue_discover_once, continue_full_pipeline_once
from app.services.pipeline.scheduler import run_due_auto_pipelines_once


def enqueue_discover_once(
    payload: PipelineActionRequest,
    *,
    execution_id: str,
    started_at: datetime,
) -> None:
    continue_discover_once_task.delay(
        payload.model_dump(mode="json"),
        execution_id,
        started_at.isoformat(),
    )


def enqueue_continue_full_pipeline(
    payload: PipelineActionRequest,
    *,
    execution_id: str,
    started_at: datetime,
) -> None:
    continue_full_pipeline_once_task.delay(
        payload.model_dump(mode="json"),
        execution_id,
        started_at.isoformat(),
    )


@celery_app.task(name="app.tasks.pipeline.continue_discover_once")
def continue_discover_once_task(
    payload: dict[str, object],
    execution_id: str,
    started_at: str,
) -> None:
    continue_discover_once(
        PipelineActionRequest.model_validate(payload),
        execution_id,
        datetime.fromisoformat(started_at),
    )


@celery_app.task(name="app.tasks.pipeline.continue_full_pipeline_once")
def continue_full_pipeline_once_task(
    payload: dict[str, object],
    execution_id: str,
    started_at: str,
) -> None:
    continue_full_pipeline_once(
        PipelineActionRequest.model_validate(payload),
        execution_id,
        datetime.fromisoformat(started_at),
    )


@celery_app.task(name="app.tasks.pipeline.dispatch_due_auto_pipelines")
def dispatch_due_auto_pipelines() -> None:
    run_due_auto_pipelines_once()
