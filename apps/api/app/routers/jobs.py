from fastapi import APIRouter, HTTPException

from app.response import created_response, success_response
from app.schemas.jobs import (
    JobCreateRequest,
    JobExecutionResponse,
    JobListResponse,
)
from app.schemas.response import ApiSuccessResponse, STANDARD_ERROR_RESPONSES
from app.repositories.job_repository import job_store
from app.services.job_executor import run_platform_job
from app.clients.worker_client import WorkerClientError

router = APIRouter(prefix="/jobs", tags=["jobs"], responses=STANDARD_ERROR_RESPONSES)


@router.get("", response_model=ApiSuccessResponse[JobListResponse])
def list_jobs():
    return success_response(
        JobListResponse(items=job_store.list()),
        message="Daftar job berhasil diambil.",
    )


@router.post("", response_model=ApiSuccessResponse[JobExecutionResponse], status_code=201)
def create_job(payload: JobCreateRequest):
    try:
        job = run_platform_job(
            account_id=payload.account_id,
            service=payload.service,
            target_url=str(payload.target_url),
            extraction_mode=payload.extraction_mode,
            extraction_config_id=payload.extraction_config_id,
        )
    except ValueError as exc:
        detail = str(exc)
        if detail == "Social account not found" or detail == "Social extraction config not found":
            raise HTTPException(status_code=404, detail=detail) from exc
        if detail.startswith("Session untuk social account ini tidak valid:"):
            raise HTTPException(status_code=409, detail=detail) from exc
        raise HTTPException(status_code=400, detail=detail) from exc
    except WorkerClientError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    return created_response(
        JobExecutionResponse(job=job),
        message="Job berhasil dibuat.",
    )
