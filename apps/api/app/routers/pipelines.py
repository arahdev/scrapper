from uuid import UUID

from fastapi import APIRouter, HTTPException

from app.schemas.pipelines import (
    PipelineActionRequest,
    PipelineExecutionListResponse,
    PipelineExecutionSummary,
    PipelineStatusResponse,
)
from app.schemas.platforms import PlatformName
from app.services.pipeline_orchestrator import (
    execute_discover_once,
    execute_full_pipeline_once,
)
from app.services.pipeline_store import pipeline_store
from app.services.worker_client import WorkerClientError

router = APIRouter(prefix="/pipelines/instagram", tags=["pipelines"])


def _validate_pipeline_payload(
    payload: PipelineActionRequest,
    *,
    require_specific_target: bool,
    require_full_pipeline: bool,
) -> None:
    if payload.stage_configs.discover_config_id is None:
        raise ValueError("Config Job 1 wajib dipilih.")
    if require_full_pipeline and payload.stage_configs.caption_config_id is None:
        raise ValueError("Config Job 2 wajib dipilih.")
    if (
        require_full_pipeline
        and payload.stage_configs.comments_enabled
        and payload.stage_configs.comments_config_id is None
    ):
        raise ValueError("Config Job 3 wajib dipilih saat comments aktif.")

    numeric_values = [
        payload.initial_limits.max_scroll,
        payload.initial_limits.stop_after_no_new_items,
        payload.incremental_limits.max_scroll,
        payload.incremental_limits.stop_after_no_new_items,
    ]
    optional_numeric_values = [
        payload.initial_limits.max_posts,
        payload.incremental_limits.max_new_posts,
        payload.incremental_limits.stop_after_existing_items,
    ]
    if any(value <= 0 for value in numeric_values):
        raise ValueError("Limit harus angka lebih dari 0.")
    if any(value is not None and value <= 0 for value in optional_numeric_values):
        raise ValueError("Limit harus angka lebih dari 0.")

    if require_specific_target and payload.target_scope != "specific_target":
        raise ValueError("Run Once hanya boleh memakai specific_target.")


@router.get("/status", response_model=PipelineStatusResponse)
def get_pipeline_status(platform: PlatformName = "instagram") -> PipelineStatusResponse:
    return pipeline_store.get_status(platform)


@router.get("/executions/latest", response_model=PipelineExecutionSummary | None)
def get_latest_execution(platform: PlatformName = "instagram") -> PipelineExecutionSummary | None:
    return pipeline_store.latest_execution(platform)


@router.get("/executions", response_model=PipelineExecutionListResponse)
def get_recent_executions(platform: PlatformName = "instagram") -> PipelineExecutionListResponse:
    return PipelineExecutionListResponse(items=pipeline_store.list_executions(platform))


@router.post("/run-discover-once", response_model=PipelineExecutionSummary)
def run_discover_once(payload: PipelineActionRequest) -> PipelineExecutionSummary:
    try:
        _validate_pipeline_payload(
            payload,
            require_specific_target=True,
            require_full_pipeline=False,
        )
        return execute_discover_once(payload)
    except ValueError as exc:
        detail = str(exc)
        if detail.startswith("Session untuk social account ini tidak valid:"):
            raise HTTPException(status_code=409, detail=detail) from exc
        if detail == "Social target account not found" or detail == "Social account not found":
            raise HTTPException(status_code=404, detail=detail) from exc
        raise HTTPException(status_code=400, detail=detail) from exc
    except WorkerClientError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.post("/run-full-pipeline-once", response_model=PipelineExecutionSummary)
def run_full_pipeline_once(payload: PipelineActionRequest) -> PipelineExecutionSummary:
    try:
        _validate_pipeline_payload(
            payload,
            require_specific_target=True,
            require_full_pipeline=True,
        )
        return execute_full_pipeline_once(payload)
    except ValueError as exc:
        detail = str(exc)
        if detail.startswith("Session untuk social account ini tidak valid:"):
            raise HTTPException(status_code=409, detail=detail) from exc
        if detail == "Social target account not found" or detail == "Social account not found":
            raise HTTPException(status_code=404, detail=detail) from exc
        raise HTTPException(status_code=400, detail=detail) from exc
    except WorkerClientError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.post("/auto/start", response_model=PipelineStatusResponse)
def start_auto_pipeline(payload: PipelineActionRequest) -> PipelineStatusResponse:
    try:
        _validate_pipeline_payload(
            payload,
            require_specific_target=False,
            require_full_pipeline=True,
        )
        if payload.target_scope != "all_active_targets":
            raise ValueError("Start Auto Pipeline harus memakai all_active_targets.")
        return pipeline_store.start_auto(
            payload.platform,
            message="Auto Pipeline aktif dan siap memproses semua active targets.",
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/auto/stop", response_model=PipelineStatusResponse)
def stop_auto_pipeline(platform: PlatformName = "instagram") -> PipelineStatusResponse:
    return pipeline_store.stop_auto(platform)


@router.post("/jobs/{job_id}/retry", response_model=PipelineExecutionSummary)
def retry_pipeline_job(job_id: UUID, platform: PlatformName = "instagram") -> PipelineExecutionSummary:
    retry_request = pipeline_store.get_retry_request(job_id)
    if retry_request is None:
        raise HTTPException(status_code=404, detail="Retry payload untuk job ini tidak ditemukan")

    retry_kind, payload = retry_request
    if payload.platform != platform:
        raise HTTPException(status_code=400, detail="Platform mismatch")

    if retry_kind == "discover-once":
        return run_discover_once(payload)
    if retry_kind == "full-pipeline-once":
        return run_full_pipeline_once(payload)
    raise HTTPException(status_code=400, detail="Retry kind tidak didukung")
