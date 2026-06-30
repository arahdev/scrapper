from fastapi import APIRouter, HTTPException

from app.schemas.jobs import (
    JobCreateRequest,
    JobExecutionResponse,
    JobListResponse,
)
from app.services.account_store import get_social_account, update_social_account_status
from app.services.extraction_config_store import get_extraction_config
from app.services.job_store import job_store
from app.services.worker_client import (
    WorkerClientError,
    execute_platform_job,
    get_platform_auth_status,
    select_platform_account,
)

router = APIRouter(prefix="/jobs", tags=["jobs"])


def _build_extraction_profile_payload(extraction_config) -> dict[str, object]:
    return {
        "name": extraction_config.name,
        "extraction_mode": extraction_config.extraction_mode,
        "candidate_selector": extraction_config.candidate_selector,
        "next_button_selector": extraction_config.next_button_selector,
        "columns": [column.model_dump() for column in extraction_config.columns],
    }


@router.get("", response_model=JobListResponse)
def list_jobs() -> JobListResponse:
    return JobListResponse(items=job_store.list())


@router.post("", response_model=JobExecutionResponse)
def create_job(payload: JobCreateRequest) -> JobExecutionResponse:
    try:
        account = get_social_account(payload.account_id, payload.service)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if account is None:
        raise HTTPException(status_code=404, detail="Social account not found")
    extraction_config = None
    if payload.extraction_config_id is not None:
        extraction_config = get_extraction_config(payload.extraction_config_id, account.platform)
        if extraction_config is None:
            raise HTTPException(status_code=404, detail="Social extraction config not found")
        if extraction_config.extraction_mode != payload.extraction_mode:
            raise HTTPException(status_code=400, detail="Extraction config mode mismatch")

    try:
        select_platform_account(account.platform, account.storage_state_path)
        auth_status = get_platform_auth_status(account.platform, "/auth/session/check")
    except WorkerClientError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc

    session_status = str(auth_status.get("status") or "UNKNOWN_ERROR")
    update_social_account_status(account.id, session_status=session_status, platform=account.platform)
    if session_status != "VALID":
        raise HTTPException(
            status_code=409,
            detail=f"Session untuk social account ini tidak valid: {session_status}",
        )

    job = job_store.create(
        service=payload.service,
        target_url=str(payload.target_url),
        extraction_mode=payload.extraction_mode,
    )
    job_store.update(job.job_id, status="running")

    try:
        worker_result = execute_platform_job(
            account.platform,
            {
                "job_id": str(job.job_id),
                "account_id": str(payload.account_id),
                "service": job.service,
                "target_url": job.target_url,
                "status": "running",
                "created_at": job.created_at.isoformat(),
                "extraction_mode": job.extraction_mode,
                "extraction_profile": (
                    _build_extraction_profile_payload(extraction_config)
                    if extraction_config
                    else None
                ),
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
