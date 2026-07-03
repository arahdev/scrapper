from app.schemas.extraction_configs import ExtractionConfigResponse
from app.schemas.jobs import ExtractionMode, JobResponse, ServiceName
from app.services.account_store import get_social_account, update_social_account_status
from app.services.extraction_config_store import get_extraction_config
from app.services.job_store import job_store
from app.services.worker_client import (
    WorkerClientError,
    execute_platform_job,
    get_platform_auth_status,
    select_platform_account,
)


def build_extraction_profile_payload(extraction_config: ExtractionConfigResponse) -> dict[str, object]:
    return {
        "name": extraction_config.name,
        "extraction_mode": extraction_config.extraction_mode,
        "candidate_selector": extraction_config.candidate_selector,
        "next_button_selector": extraction_config.next_button_selector,
        "columns": [column.model_dump() for column in extraction_config.columns],
    }


def run_platform_job(
    *,
    account_id,
    service: ServiceName,
    target_url: str,
    extraction_mode: ExtractionMode,
    extraction_config_id=None,
    target_account_id=None,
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

    select_platform_account(account.platform, account.storage_state_path)
    auth_status = get_platform_auth_status(account.platform, "/auth/session/check")

    session_status = str(auth_status.get("status") or "UNKNOWN_ERROR")
    update_social_account_status(account.id, session_status=session_status, platform=account.platform)
    if session_status != "VALID":
        raise ValueError(f"Session untuk social account ini tidak valid: {session_status}")

    job = job_store.create(
        service=service,
        target_url=target_url,
        extraction_mode=extraction_mode,
        target_account_id=target_account_id,
        config_id=extraction_config_id,
    )
    job_store.update(job.job_id, status="running")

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
    )

    return job_store.update(
        job.job_id,
        status=worker_result.get("status", "failed"),
        result=worker_result.get("result"),
        error=worker_result.get("error"),
    )
