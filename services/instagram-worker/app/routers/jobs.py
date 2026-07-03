from fastapi import APIRouter

from app.contracts import ScrapeJob, WorkerExecutionResult
from app.session_runtime import SESSION
from app.services.comment_scroll import run_comment_scroll_loop
from app.services.post_scroll import run_post_scroll_loop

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
        if job.extraction_mode == "post":
            preview = run_post_scroll_loop(preview, job.execution_options)
        elif job.extraction_mode == "comment":
            preview = run_comment_scroll_loop(preview, job.execution_options)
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
