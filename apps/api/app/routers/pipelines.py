from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, HTTPException

from app.response import success_response
from app.schemas.pipelines import (
    PipelineActionRequest,
    PipelineExecutionListResponse,
    PipelineExecutionSummary,
    PipelineStatusResponse,
)
from app.schemas.platforms import PlatformName
from app.schemas.response import ApiSuccessResponse, STANDARD_ERROR_RESPONSES
from app.services.pipeline_orchestrator import (
    continue_full_pipeline_once,
    execute_discover_once,
    submit_full_pipeline_once,
)
from app.repositories.pipeline_repository import pipeline_store
from app.services.pipeline.validation import validate_pipeline_payload
from app.clients.worker_client import WorkerClientError

router = APIRouter(prefix="/pipelines/instagram", tags=["pipelines"], responses=STANDARD_ERROR_RESPONSES)


def _submit_full_pipeline(
    payload: PipelineActionRequest,
    background_tasks: BackgroundTasks,
) -> PipelineExecutionSummary:
    if pipeline_store.has_running_execution(payload.platform, job_type="full_pipeline"):
        raise HTTPException(
            status_code=409,
            detail="Full Pipeline masih berjalan untuk platform ini. Tunggu sampai selesai sebelum menjalankan target berikutnya.",
        )
    summary = submit_full_pipeline_once(payload)
    background_tasks.add_task(
        continue_full_pipeline_once,
        payload,
        summary.job_id,
        summary.started_at,
    )
    return summary


@router.get("/status", response_model=ApiSuccessResponse[PipelineStatusResponse])
def get_pipeline_status(platform: PlatformName = "instagram"):
    return success_response(
        pipeline_store.get_status(platform),
        message="Status pipeline berhasil diambil.",
    )


@router.get("/executions/latest", response_model=ApiSuccessResponse[PipelineExecutionSummary | None])
def get_latest_execution(platform: PlatformName = "instagram"):
    return success_response(
        pipeline_store.latest_execution(platform),
        message="Eksekusi pipeline terbaru berhasil diambil.",
    )


@router.get("/executions", response_model=ApiSuccessResponse[PipelineExecutionListResponse])
def get_recent_executions(platform: PlatformName = "instagram"):
    return success_response(
        PipelineExecutionListResponse(items=pipeline_store.list_executions(platform)),
        message="Riwayat eksekusi pipeline berhasil diambil.",
    )


@router.post("/run-discover-once", response_model=ApiSuccessResponse[PipelineExecutionSummary])
def run_discover_once(payload: PipelineActionRequest):
    try:
        validate_pipeline_payload(
            payload,
            require_specific_target=True,
            require_full_pipeline=False,
        )
        return success_response(
            execute_discover_once(payload),
            message="Discover pipeline berhasil dijalankan.",
        )
    except ValueError as exc:
        detail = str(exc)
        if detail.startswith("Session untuk social account ini tidak valid:"):
            raise HTTPException(status_code=409, detail=detail) from exc
        if detail == "Social target account not found" or detail == "Social account not found":
            raise HTTPException(status_code=404, detail=detail) from exc
        raise HTTPException(status_code=400, detail=detail) from exc
    except WorkerClientError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.post("/run-full-pipeline-once", response_model=ApiSuccessResponse[PipelineExecutionSummary])
def run_full_pipeline_once(
    payload: PipelineActionRequest,
    background_tasks: BackgroundTasks,
):
    try:
        validate_pipeline_payload(
            payload,
            require_specific_target=True,
            require_full_pipeline=True,
        )
        return success_response(
            _submit_full_pipeline(payload, background_tasks),
            message="Full pipeline berhasil dijalankan.",
        )
    except ValueError as exc:
        detail = str(exc)
        if detail.startswith("Session untuk social account ini tidak valid:"):
            raise HTTPException(status_code=409, detail=detail) from exc
        if detail == "Social target account not found" or detail == "Social account not found":
            raise HTTPException(status_code=404, detail=detail) from exc
        raise HTTPException(status_code=400, detail=detail) from exc
    except WorkerClientError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.post("/auto/start", response_model=ApiSuccessResponse[PipelineStatusResponse])
def start_auto_pipeline(payload: PipelineActionRequest):
    try:
        validate_pipeline_payload(
            payload,
            require_specific_target=False,
            require_full_pipeline=True,
        )
        if payload.target_scope != "all_active_targets":
            raise ValueError("Start Auto Pipeline harus memakai all_active_targets.")
        return success_response(
            pipeline_store.start_auto(
                payload.platform,
                message="Auto Pipeline aktif dan siap memproses semua active targets.",
            ),
            message="Auto pipeline berhasil diaktifkan.",
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/auto/stop", response_model=ApiSuccessResponse[PipelineStatusResponse])
def stop_auto_pipeline(platform: PlatformName = "instagram"):
    return success_response(
        pipeline_store.stop_auto(platform),
        message="Auto pipeline berhasil dihentikan.",
    )


@router.post("/jobs/{job_id}/retry", response_model=ApiSuccessResponse[PipelineExecutionSummary])
def retry_pipeline_job(
    job_id: UUID,
    background_tasks: BackgroundTasks,
    platform: PlatformName = "instagram",
):
    retry_request = pipeline_store.get_retry_request(job_id)
    if retry_request is None:
        raise HTTPException(status_code=404, detail="Retry payload untuk job ini tidak ditemukan")

    retry_kind, payload = retry_request
    if payload.platform != platform:
        raise HTTPException(status_code=400, detail="Platform mismatch")

    if retry_kind == "discover-once":
        return run_discover_once(payload)
    if retry_kind == "full-pipeline-once":
        return success_response(
            _submit_full_pipeline(payload, background_tasks),
            message="Retry full pipeline berhasil dijalankan.",
        )
    raise HTTPException(status_code=400, detail="Retry kind tidak didukung")
