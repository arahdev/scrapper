from __future__ import annotations

from app.clients.worker_client import WorkerClientError, execute_platform_job, pick_platform_job_worker
from app.features.jobs.repository import get_extraction_config, get_social_account, job_store
from app.features.jobs.schemas import ExtractionMode, JobCreateRequest, JobResponse, ServiceName
from app.services.accounts.sessions import ensure_valid_account_session
from app.services.extraction_profiles import build_extraction_profile_payload


def list_jobs() -> list[JobResponse]:
    return job_store.list()


def create_job(payload: JobCreateRequest) -> JobResponse:
    return run_platform_job(
        account_id=payload.account_id,
        service=payload.service,
        target_url=str(payload.target_url),
        extraction_mode=payload.extraction_mode,
        extraction_config_id=payload.extraction_config_id,
    )


def run_platform_job(
    *,
    account_id,
    service: ServiceName,
    target_url: str,
    extraction_mode: ExtractionMode,
    extraction_config_id=None,
    target_account_id=None,
    pipeline_job_id=None,
    execution_options: dict[str, object] | None = None,
) -> JobResponse:
    account = get_social_account(account_id, service)
    if account is None:
        raise ValueError("Social account not found")

    extraction_config = None
    if extraction_config_id is not None:
        extraction_config = get_extraction_config(extraction_config_id, account.platform)
        if extraction_config is None:
            raise ValueError("Social extraction config not found")
        if extraction_config.extraction_mode != extraction_mode:
            raise ValueError("Extraction config mode mismatch")

    ensure_valid_account_session(account)

    assigned_worker_url, assigned_worker = pick_platform_job_worker(account.platform)

    job = job_store.create(
        service=service,
        target_url=target_url,
        extraction_mode=extraction_mode,
        target_account_id=target_account_id,
        config_id=extraction_config_id,
        pipeline_job_id=pipeline_job_id,
        assigned_worker=assigned_worker,
    )
    job_store.update(job.job_id, status="running", assigned_worker=assigned_worker)

    try:
        worker_result = execute_platform_job(
            account.platform,
            {
                "job_id": str(job.job_id),
                "account_id": str(account_id),
                "service": job.service,
                "target_url": job.target_url,
                "status": "running",
                "created_at": job.created_at.isoformat(),
                "extraction_mode": job.extraction_mode,
                "extraction_profile": (
                    build_extraction_profile_payload(extraction_config) if extraction_config else None
                ),
                "execution_options": execution_options,
            },
            storage_state_path=account.storage_state_path,
            worker_url=assigned_worker_url,
        )
    except WorkerClientError as exc:
        job_store.update(
            job.job_id,
            status="failed",
            error=str(exc),
            assigned_worker=assigned_worker,
        )
        raise

    stored_job = job_store.update(
        job.job_id,
        status=worker_result.get("status", "failed"),
        result=worker_result.get("result"),
        error=worker_result.get("error"),
        assigned_worker=assigned_worker,
    )
    return stored_job.model_copy(
        update={
            # Return the full worker payload to in-process callers like pipeline orchestration,
            # while the persisted job summary in the database stays compact.
            "result": worker_result.get("result"),
        }
    )
