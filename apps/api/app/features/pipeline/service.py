from __future__ import annotations

from uuid import UUID

from fastapi import BackgroundTasks

from app.clients.worker_client import WorkerClientError
from app.features.jobs.repository import job_store
from app.features.jobs.schemas import ExtractionJobDetailListResponse
from app.features.pipeline.repository import pipeline_store
from app.features.pipeline.schemas import (
    PipelineActionRequest,
    PipelineExecutionListResponse,
    PipelineExecutionSummary,
    PipelineStatusResponse,
)
from app.services.pipeline.execution import continue_full_pipeline_once, execute_discover_once, submit_full_pipeline_once
from app.services.pipeline.validation import validate_pipeline_payload


class PipelineServiceError(ValueError):
    status_code = 400


class PipelineBadRequestError(PipelineServiceError):
    status_code = 400


class PipelineNotFoundError(PipelineServiceError):
    status_code = 404


class PipelineConflictError(PipelineServiceError):
    status_code = 409


def _translate_validation_error(exc: ValueError) -> PipelineServiceError:
    detail = str(exc)
    if detail.startswith("Session untuk social account ini tidak valid:"):
        return PipelineConflictError(detail)
    if detail == "Social target account not found" or detail == "Social account not found":
        return PipelineNotFoundError(detail)
    return PipelineBadRequestError(detail)


def _submit_full_pipeline(
    payload: PipelineActionRequest,
    background_tasks: BackgroundTasks,
) -> PipelineExecutionSummary:
    if pipeline_store.has_running_execution(payload.platform, job_type="full_pipeline"):
        raise PipelineConflictError(
            "Full Pipeline masih berjalan untuk platform ini. Tunggu sampai selesai sebelum menjalankan target berikutnya."
        )
    summary = submit_full_pipeline_once(payload)
    background_tasks.add_task(
        continue_full_pipeline_once,
        payload,
        summary.job_id,
        summary.started_at,
    )
    return summary


def get_pipeline_status(platform) -> PipelineStatusResponse:
    return pipeline_store.get_status(platform)


def get_latest_execution(platform) -> PipelineExecutionSummary | None:
    return pipeline_store.latest_execution(platform)


def get_recent_executions(platform) -> PipelineExecutionListResponse:
    return PipelineExecutionListResponse(items=pipeline_store.list_executions(platform))


def get_execution_detail(job_id: UUID, platform) -> PipelineExecutionSummary | None:
    return pipeline_store.get_execution(platform, job_id)


def get_execution_jobs(
    job_id: UUID,
    platform,
    *,
    page: int = 1,
    page_size: int = 10,
) -> ExtractionJobDetailListResponse:
    return job_store.list_by_pipeline_job(
        pipeline_job_id=job_id,
        service=platform,
        page=page,
        page_size=page_size,
    )


def run_discover_once(payload: PipelineActionRequest) -> PipelineExecutionSummary:
    try:
        validate_pipeline_payload(
            payload,
            require_specific_target=True,
            require_full_pipeline=False,
        )
        return execute_discover_once(payload)
    except ValueError as exc:
        raise _translate_validation_error(exc) from exc


def run_full_pipeline_once(
    payload: PipelineActionRequest,
    background_tasks: BackgroundTasks,
) -> PipelineExecutionSummary:
    try:
        validate_pipeline_payload(
            payload,
            require_specific_target=True,
            require_full_pipeline=True,
        )
        return _submit_full_pipeline(payload, background_tasks)
    except ValueError as exc:
        raise _translate_validation_error(exc) from exc


def start_auto_pipeline(payload: PipelineActionRequest) -> PipelineStatusResponse:
    try:
        validate_pipeline_payload(
            payload,
            require_specific_target=False,
            require_full_pipeline=True,
        )
        if payload.target_scope != "all_active_targets":
            raise PipelineBadRequestError("Start Auto Pipeline harus memakai all_active_targets.")
        return pipeline_store.start_auto(
            payload.platform,
            message="Auto Pipeline aktif dan siap memproses semua active targets.",
        )
    except ValueError as exc:
        raise _translate_validation_error(exc) from exc


def stop_auto_pipeline(platform) -> PipelineStatusResponse:
    return pipeline_store.stop_auto(platform)


def retry_pipeline_job(
    job_id: UUID,
    background_tasks: BackgroundTasks,
    platform,
) -> PipelineExecutionSummary:
    retry_request = pipeline_store.get_retry_request(job_id)
    if retry_request is None:
        raise PipelineNotFoundError("Retry payload untuk job ini tidak ditemukan")

    retry_kind, payload = retry_request
    if payload.platform != platform:
        raise PipelineBadRequestError("Platform mismatch")

    if retry_kind == "discover-once":
        return run_discover_once(payload)
    if retry_kind == "full-pipeline-once":
        return _submit_full_pipeline(payload, background_tasks)
    raise PipelineBadRequestError("Retry kind tidak didukung")
