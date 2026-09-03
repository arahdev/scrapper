from __future__ import annotations

from uuid import UUID
from uuid import uuid4

from app.clients.worker_client import WorkerClientError
from app.features.jobs.repository import job_store
from app.features.jobs.schemas import ExtractionJobDetailListResponse
from app.features.pipeline.repository import pipeline_store
from app.features.pipeline.schemas import (
    PipelineActionRequest,
    PipelineCycleSummaryListResponse,
    PipelineDispatchResponse,
    PipelineExecutionListResponse,
    PipelineExecutionSummary,
    PipelineScheduleUpdateRequest,
    PipelineStatusResponse,
    WorkerPoolSessionListResponse,
)
from app.clients.worker_client import list_platform_session_statuses
from app.services.pipeline.execution import payload_for_target, resolve_targets, submit_discover_once, submit_full_pipeline_once
from app.tasks.pipeline import enqueue_continue_full_pipeline, enqueue_discover_once
from app.services.pipeline.schedule import normalize_fixed_execution_times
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


def _dispatch_discover_once(
    payload: PipelineActionRequest,
) -> PipelineDispatchResponse:
    targets = resolve_targets(payload)
    items: list[PipelineExecutionSummary] = []
    for target in targets:
        target_payload = payload_for_target(payload, target.id)
        summary = submit_discover_once(target_payload, assigned_worker=None)
        enqueue_discover_once(
            target_payload,
            execution_id=str(summary.job_id),
            started_at=summary.started_at,
        )
        items.append(summary)
    return PipelineDispatchResponse(
        items=items,
        total_targets=len(items),
        skipped_target_ids=[],
        skipped_targets=[],
    )


def _submit_full_pipeline(
    payload: PipelineActionRequest,
) -> PipelineDispatchResponse:
    targets = resolve_targets(payload)
    active_target_ids = set(
        pipeline_store.list_active_target_execution_ids(
            payload.platform,
            job_type="full_pipeline",
            target_account_ids=[target.id for target in targets],
        )
    )
    skipped_targets = [target for target in targets if target.id in active_target_ids]
    available_targets = [target for target in targets if target.id not in active_target_ids]
    if not available_targets:
        raise PipelineConflictError(
            "Full Pipeline untuk target yang dipilih masih queued atau running. Tunggu target tersebut selesai sebelum submit ulang."
        )

    targets = available_targets
    cycle_id = uuid4()
    items: list[PipelineExecutionSummary] = []
    for target in targets:
        target_payload = payload_for_target(payload, target.id)
        summary = submit_full_pipeline_once(
            target_payload,
            assigned_worker=None,
            cycle_id=cycle_id,
            mark_manual_activity=False,
        )
        items.append(summary)
    pipeline_store.mark_manual_activity(payload.platform, "Run Full Pipeline Once masuk queue.")
    for item, target in zip(items, targets, strict=False):
        target_payload = payload_for_target(payload, target.id)
        enqueue_continue_full_pipeline(
            target_payload,
            execution_id=str(item.job_id),
            started_at=item.started_at,
            cycle_id=str(cycle_id),
        )
    return PipelineDispatchResponse(
        items=items,
        total_targets=len(items),
        skipped_target_ids=[target.id for target in skipped_targets],
        skipped_targets=[f"{target.label} (@{target.username})" for target in skipped_targets],
    )


def get_pipeline_status(platform) -> PipelineStatusResponse:
    return pipeline_store.get_status(platform)


def get_worker_pool_sessions(platform) -> WorkerPoolSessionListResponse:
    return WorkerPoolSessionListResponse(items=list_platform_session_statuses(platform))


def get_latest_execution(platform) -> PipelineExecutionSummary | None:
    return pipeline_store.latest_execution(platform)


def get_recent_executions(platform) -> PipelineExecutionListResponse:
    return PipelineExecutionListResponse(items=pipeline_store.list_executions(platform))


def get_recent_cycle_summaries(platform) -> PipelineCycleSummaryListResponse:
    return PipelineCycleSummaryListResponse(items=pipeline_store.list_cycle_summaries(platform))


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


def run_discover_once(payload: PipelineActionRequest) -> PipelineDispatchResponse:
    try:
        validate_pipeline_payload(
            payload,
            require_full_pipeline=False,
        )
        return _dispatch_discover_once(payload)
    except ValueError as exc:
        raise _translate_validation_error(exc) from exc


def run_full_pipeline_once(
    payload: PipelineActionRequest,
) -> PipelineDispatchResponse:
    try:
        validate_pipeline_payload(
            payload,
            require_full_pipeline=True,
        )
        return _submit_full_pipeline(payload)
    except ValueError as exc:
        raise _translate_validation_error(exc) from exc


def start_auto_pipeline(payload: PipelineActionRequest) -> PipelineStatusResponse:
    try:
        validate_pipeline_payload(
            payload,
            require_full_pipeline=True,
        )
        return pipeline_store.start_auto(
            payload.platform,
            auto_payload=payload,
            message="Auto Pipeline aktif dan siap memproses target yang dipilih.",
        )
    except ValueError as exc:
        raise _translate_validation_error(exc) from exc


def stop_auto_pipeline(platform) -> PipelineStatusResponse:
    return pipeline_store.stop_auto(platform)


def update_auto_pipeline_schedule(
    platform,
    payload: PipelineScheduleUpdateRequest,
) -> PipelineStatusResponse:
    fixed_execution_times = normalize_fixed_execution_times(payload.schedule_fixed_times)
    return pipeline_store.update_auto_schedule(
        platform,
        schedule_mode=payload.schedule_mode,
        interval_hours=payload.schedule_interval_hours,
        fixed_execution_times=fixed_execution_times,
    )


def retry_pipeline_job(
    job_id: UUID,
    platform,
) -> PipelineExecutionSummary:
    retry_request = pipeline_store.get_retry_request(job_id)
    if retry_request is None:
        raise PipelineNotFoundError("Retry payload untuk job ini tidak ditemukan")

    retry_kind, payload = retry_request
    if payload.platform != platform:
        raise PipelineBadRequestError("Platform mismatch")

    if retry_kind == "discover-once":
        dispatch = run_discover_once(payload)
        return dispatch.items[0]
    if retry_kind == "full-pipeline-once":
        return _submit_full_pipeline(payload).items[0]
    raise PipelineBadRequestError("Retry kind tidak didukung")
