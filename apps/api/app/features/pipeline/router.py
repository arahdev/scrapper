from uuid import UUID

from fastapi import APIRouter, HTTPException

from app.clients.worker_client import WorkerClientError
from app.features.jobs.schemas import ExtractionJobDetailListResponse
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
from app.features.pipeline.service import (
    get_execution_jobs as get_execution_jobs_service,
    get_execution_detail as get_execution_detail_service,
    PipelineBadRequestError,
    PipelineConflictError,
    PipelineNotFoundError,
    get_latest_execution as get_latest_execution_service,
    get_recent_cycle_summaries as get_recent_cycle_summaries_service,
    get_pipeline_status as get_pipeline_status_service,
    get_recent_executions as get_recent_executions_service,
    get_worker_pool_sessions as get_worker_pool_sessions_service,
    retry_pipeline_job as retry_pipeline_job_service,
    run_discover_once as run_discover_once_service,
    run_full_pipeline_once as run_full_pipeline_once_service,
    start_auto_pipeline as start_auto_pipeline_service,
    stop_auto_pipeline as stop_auto_pipeline_service,
    update_auto_pipeline_schedule as update_auto_pipeline_schedule_service,
)
from app.features.shared.platforms import PlatformName
from app.features.shared.response import ApiSuccessResponse, STANDARD_ERROR_RESPONSES
from app.response import success_response

router = APIRouter(prefix="/pipelines/instagram", tags=["pipelines"], responses=STANDARD_ERROR_RESPONSES)

def _raise_pipeline_http_error(exc: Exception) -> None:
    if isinstance(exc, PipelineNotFoundError):
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    if isinstance(exc, PipelineConflictError):
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    if isinstance(exc, PipelineBadRequestError):
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/status", response_model=ApiSuccessResponse[PipelineStatusResponse])
def get_pipeline_status(platform: PlatformName = "instagram"):
    return success_response(
        get_pipeline_status_service(platform),
        message="Status pipeline berhasil diambil.",
    )


@router.get("/workers", response_model=ApiSuccessResponse[WorkerPoolSessionListResponse])
def get_worker_pool_sessions(platform: PlatformName = "instagram"):
    return success_response(
        get_worker_pool_sessions_service(platform),
        message="Status worker pool berhasil diambil.",
    )


@router.get("/executions/latest", response_model=ApiSuccessResponse[PipelineExecutionSummary | None])
def get_latest_execution(platform: PlatformName = "instagram"):
    return success_response(
        get_latest_execution_service(platform),
        message="Eksekusi pipeline terbaru berhasil diambil.",
    )


@router.get("/executions", response_model=ApiSuccessResponse[PipelineExecutionListResponse])
def get_recent_executions(platform: PlatformName = "instagram"):
    return success_response(
        get_recent_executions_service(platform),
        message="Riwayat eksekusi pipeline berhasil diambil.",
    )


@router.get("/executions/cycles", response_model=ApiSuccessResponse[PipelineCycleSummaryListResponse])
def get_recent_cycle_summaries(platform: PlatformName = "instagram"):
    return success_response(
        get_recent_cycle_summaries_service(platform),
        message="Ringkasan siklus pipeline berhasil diambil.",
    )


@router.get("/executions/{job_id}", response_model=ApiSuccessResponse[PipelineExecutionSummary | None])
def get_execution_detail(job_id: UUID, platform: PlatformName = "instagram"):
    return success_response(
        get_execution_detail_service(job_id, platform),
        message="Detail eksekusi pipeline berhasil diambil.",
    )


@router.get("/executions/{job_id}/jobs", response_model=ApiSuccessResponse[ExtractionJobDetailListResponse])
def get_execution_jobs(
    job_id: UUID,
    platform: PlatformName = "instagram",
    page: int = 1,
    page_size: int = 10,
):
    return success_response(
        get_execution_jobs_service(job_id, platform, page=page, page_size=page_size),
        message="Detail social extraction jobs berhasil diambil.",
    )


@router.post("/run-discover-once", response_model=ApiSuccessResponse[PipelineDispatchResponse])
def run_discover_once(payload: PipelineActionRequest):
    try:
        return success_response(
            run_discover_once_service(payload),
            message="Discover pipeline berhasil dijalankan.",
        )
    except (PipelineBadRequestError, PipelineNotFoundError, PipelineConflictError) as exc:
        _raise_pipeline_http_error(exc)
    except WorkerClientError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.post("/run-full-pipeline-once", response_model=ApiSuccessResponse[PipelineDispatchResponse])
def run_full_pipeline_once(
    payload: PipelineActionRequest,
):
    try:
        return success_response(
            run_full_pipeline_once_service(payload),
            message="Full pipeline berhasil dijalankan.",
        )
    except (PipelineBadRequestError, PipelineNotFoundError, PipelineConflictError) as exc:
        _raise_pipeline_http_error(exc)
    except WorkerClientError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.post("/auto/start", response_model=ApiSuccessResponse[PipelineStatusResponse])
def start_auto_pipeline(payload: PipelineActionRequest):
    try:
        return success_response(
            start_auto_pipeline_service(payload),
            message="Auto pipeline berhasil diaktifkan.",
        )
    except (PipelineBadRequestError, PipelineNotFoundError, PipelineConflictError) as exc:
        _raise_pipeline_http_error(exc)


@router.post("/auto/stop", response_model=ApiSuccessResponse[PipelineStatusResponse])
def stop_auto_pipeline(platform: PlatformName = "instagram"):
    return success_response(
        stop_auto_pipeline_service(platform),
        message="Auto pipeline berhasil dihentikan.",
    )


@router.put("/auto/schedule", response_model=ApiSuccessResponse[PipelineStatusResponse])
def update_auto_pipeline_schedule(
    payload: PipelineScheduleUpdateRequest,
    platform: PlatformName = "instagram",
):
    try:
        return success_response(
            update_auto_pipeline_schedule_service(platform, payload),
            message="Jadwal auto pipeline berhasil diperbarui.",
        )
    except (PipelineBadRequestError, PipelineNotFoundError, PipelineConflictError) as exc:
        _raise_pipeline_http_error(exc)


@router.post("/jobs/{job_id}/retry", response_model=ApiSuccessResponse[PipelineExecutionSummary])
def retry_pipeline_job(
    job_id: UUID,
    platform: PlatformName = "instagram",
):
    try:
        return success_response(
            retry_pipeline_job_service(job_id, platform),
            message="Retry full pipeline berhasil dijalankan.",
        )
    except (PipelineBadRequestError, PipelineNotFoundError, PipelineConflictError) as exc:
        _raise_pipeline_http_error(exc)
    except WorkerClientError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
