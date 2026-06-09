from fastapi import APIRouter, HTTPException

from app.schemas.jobs import (
    JobCreateRequest,
    JobExecutionResponse,
    JobListResponse,
)
from app.services.job_store import job_store
from app.services.worker_client import WorkerClientError, execute_instagram_job

router = APIRouter(prefix="/jobs", tags=["jobs"])


@router.get("", response_model=JobListResponse)
def list_jobs() -> JobListResponse:
    return JobListResponse(items=job_store.list())


@router.post("", response_model=JobExecutionResponse)
def create_job(payload: JobCreateRequest) -> JobExecutionResponse:
    job = job_store.create(
        service=payload.service,
        target_url=str(payload.target_url),
        extraction_mode=payload.extraction_mode,
    )
    job_store.update(job.job_id, status="running")

    try:
        worker_result = execute_instagram_job(
            {
                "job_id": str(job.job_id),
                "service": job.service,
                "target_url": job.target_url,
                "status": "running",
                "created_at": job.created_at.isoformat(),
                "extraction_mode": job.extraction_mode,
            }
        )
    except WorkerClientError as exc:
        failed_job = job_store.update(job.job_id, status="failed", error=str(exc))
        raise HTTPException(status_code=502, detail=failed_job.error) from exc

    final_job = job_store.update(
        job.job_id,
        status=worker_result.get("status", "failed"),
        result=worker_result.get("result"),
        error=worker_result.get("error"),
    )
    return JobExecutionResponse(job=final_job)
