from fastapi import APIRouter, HTTPException

from app.clients.worker_client import WorkerClientError
from app.features.jobs.schemas import JobCreateRequest, JobExecutionResponse, JobListResponse
from app.features.shared.response import ApiSuccessResponse, STANDARD_ERROR_RESPONSES
from app.features.jobs.service import create_job, list_jobs
from app.response import created_response, success_response

router = APIRouter(prefix="/jobs", tags=["jobs"], responses=STANDARD_ERROR_RESPONSES)


@router.get("", response_model=ApiSuccessResponse[JobListResponse])
def list_jobs_route():
    return success_response(
        JobListResponse(items=list_jobs()),
        message="Daftar job berhasil diambil.",
    )


@router.post("", response_model=ApiSuccessResponse[JobExecutionResponse], status_code=201)
def create_job_route(payload: JobCreateRequest):
    try:
        job = create_job(payload)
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
