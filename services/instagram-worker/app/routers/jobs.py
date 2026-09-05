import json
import logging

from fastapi import APIRouter

from app.contracts import ScrapeJob, WorkerExecutionResult
from app.session_runtime import SESSION
from app.services.memory import instagram_memory_state
from app.services.auto_scroll import run_auto_scroll_loop

logger = logging.getLogger(__name__)
router = APIRouter(tags=["jobs"])


@router.post("/jobs/execute", response_model=WorkerExecutionResult)
def execute_job(job: ScrapeJob) -> WorkerExecutionResult:
    result: dict | None = None
    include_processing_rows = bool((job.execution_options or {}).get("include_processing_rows"))
    logger.warning(
        "instagram_memory_state event=JOB_START state=%s",
        json.dumps(
            instagram_memory_state(
                job_id=str(job.job_id),
                status=SESSION.status(),
            ),
            sort_keys=True,
        ),
    )
    try:
        result = SESSION.open(
            str(job.target_url),
            headless=True,
            extraction_mode=job.extraction_mode,
            extraction_profile=job.extraction_profile,
        )
        if job.extraction_mode in {"post", "comment"}:
            result = run_auto_scroll_loop(
                result,
                job.execution_options,
                extraction_mode=job.extraction_mode,
            )
        result = _prepare_result_payload(result, include_processing_rows=include_processing_rows)
        logger.warning(
            "instagram_memory_state event=JOB_END state=%s",
            json.dumps(
                instagram_memory_state(
                    job_id=str(job.job_id),
                    status=SESSION.status(),
                    result=result,
                ),
                sort_keys=True,
            ),
        )
        return WorkerExecutionResult(
            job_id=job.job_id,
            status="succeeded",
            result=result,
        )
    except Exception as exc:
        logger.warning(
            "instagram_memory_state event=JOB_END state=%s",
            json.dumps(
                instagram_memory_state(
                    job_id=str(job.job_id),
                    status=SESSION.status(),
                    result=result,
                ),
                sort_keys=True,
            ),
        )
        return WorkerExecutionResult(
            job_id=job.job_id,
            status="failed",
            error=str(exc),
        )
    finally:
        SESSION.close_page()
        logger.warning(
            "instagram_memory_state event=PAGE_CLEANUP state=%s",
            json.dumps(
                instagram_memory_state(
                    job_id=str(job.job_id),
                    status=SESSION.status(),
                    result=result,
                ),
                sort_keys=True,
            ),
        )


def _prepare_result_payload(result: dict, *, include_processing_rows: bool) -> dict:
    if include_processing_rows:
        return result
    compact = dict(result)
    compact.pop("processing_rows", None)
    return compact
