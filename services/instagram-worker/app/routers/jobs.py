from fastapi import APIRouter

from app.contracts import ScrapeJob, WorkerExecutionResult
from app.session_runtime import SESSION
from app.services.auto_scroll import run_auto_scroll_loop

router = APIRouter(tags=["jobs"])


@router.post("/jobs/execute", response_model=WorkerExecutionResult)
def execute_job(job: ScrapeJob) -> WorkerExecutionResult:
    try:
        preview = SESSION.open(
            str(job.target_url),
            headless=True,
            extraction_mode=job.extraction_mode,
            extraction_profile=job.extraction_profile,
        )
        if job.extraction_mode in {"post", "comment"}:
            preview = run_auto_scroll_loop(
                preview,
                job.execution_options,
                extraction_mode=job.extraction_mode,
            )
        return WorkerExecutionResult(
            job_id=job.job_id,
            status="succeeded",
            result=preview,
        )
    except Exception as exc:
        return WorkerExecutionResult(
            job_id=job.job_id,
            status="failed",
            error=str(exc),
        )
