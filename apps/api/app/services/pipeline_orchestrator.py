from datetime import UTC, datetime
from uuid import uuid4

from app.schemas.jobs import ExtractionMode
from app.schemas.pipelines import (
    PipelineActionRequest,
    PipelineExecutionSummary,
    PipelineStage1Progress,
    PipelineStage2Progress,
    PipelineStage3Progress,
    PipelineStageProgress,
)
from app.schemas.targets import SocialTargetAccountResponse
from app.services.job_executor import run_platform_job
from app.services.pipeline_store import pipeline_store
from app.services.target_account_store import (
    get_social_target_account,
    list_social_target_accounts,
)
from app.services.worker_client import WorkerClientError


def _format_duration(started_at: datetime, finished_at: datetime) -> str:
    total_seconds = max(0, int((finished_at - started_at).total_seconds()))
    minutes, seconds = divmod(total_seconds, 60)
    hours, minutes = divmod(minutes, 60)
    if hours > 0:
        return f"{hours}j {minutes}m"
    if minutes > 0:
        return f"{minutes}m {seconds}d"
    return f"{seconds}d"


def _resolve_targets(payload: PipelineActionRequest) -> list[SocialTargetAccountResponse]:
    if payload.target_scope == "all_active_targets":
        targets = list_social_target_accounts(payload.platform)
        if not targets:
            raise ValueError("Belum ada active target account untuk Auto Pipeline.")
        return targets

    if payload.target_account_id is not None:
        target = get_social_target_account(payload.target_account_id, payload.platform)
        if target is None:
            raise ValueError("Social target account not found")
        return [target]

    if payload.fallback_profile_url is None:
        raise ValueError("Fallback Profile URL wajib diisi untuk specific target.")

    return [
        SocialTargetAccountResponse(
            id=uuid4(),
            platform=payload.platform,
            label="Manual Target",
            username=str(payload.fallback_profile_url).rstrip("/").split("/")[-1] or "manual-target",
            target_url=str(payload.fallback_profile_url),
            is_active=True,
            last_crawled_at=None,
            created_at=datetime.now(UTC),
            updated_at=datetime.now(UTC),
        )
    ]


def _run_stage(
    *,
    payload: PipelineActionRequest,
    target_url: str,
    extraction_mode: ExtractionMode,
    extraction_config_id,
):
    return run_platform_job(
        account_id=payload.account_id,
        service=payload.platform,
        target_url=target_url,
        extraction_mode=extraction_mode,
        extraction_config_id=extraction_config_id,
    )


def execute_discover_once(payload: PipelineActionRequest) -> PipelineExecutionSummary:
    started_at = datetime.now(UTC)
    targets = _resolve_targets(payload)
    target = targets[0]

    try:
        stage_started_at = datetime.now(UTC)
        job = _run_stage(
            payload=payload,
            target_url=target.target_url,
            extraction_mode="post",
            extraction_config_id=payload.stage_configs.discover_config_id,
        )
        stage_finished_at = datetime.now(UTC)
    except (ValueError, WorkerClientError) as exc:
        pipeline_store.mark_error(payload.platform, str(exc))
        raise

    finished_at = datetime.now(UTC)
    failed = 1 if job.error or job.status == "failed" else 0
    summary = PipelineExecutionSummary(
        job_id=job.job_id,
        execution_type="manual_once",
        job_type="discover_profile_posts",
        target_account=f"{target.label} (@{target.username})",
        status=job.status,
        started_at=started_at,
        finished_at=finished_at,
        duration=_format_duration(started_at, finished_at),
        error_message=job.error,
        found=(job.result or {}).get("candidate_count"),
        new=(job.result or {}).get("extracted_row_count"),
        processed=(job.result or {}).get("extracted_row_count"),
        failed=failed,
        stage_progress=PipelineStageProgress(
            job_1=PipelineStage1Progress(
                found=(job.result or {}).get("candidate_count"),
                new=(job.result or {}).get("extracted_row_count"),
                existing=0,
                duration=_format_duration(stage_started_at, stage_finished_at),
            )
        ),
    )
    pipeline_store.mark_manual_activity(payload.platform, "Run Discover Once selesai.")
    return pipeline_store.record_execution(
        payload.platform,
        summary,
        retry_kind="discover-once",
        retry_payload=payload,
    )


def execute_full_pipeline_once(payload: PipelineActionRequest) -> PipelineExecutionSummary:
    started_at = datetime.now(UTC)
    targets = _resolve_targets(payload)
    target = targets[0]

    stage_progress = PipelineStageProgress()
    errors: list[str] = []
    found = None
    processed_total = 0

    try:
        stage1_started = datetime.now(UTC)
        job1 = _run_stage(
            payload=payload,
            target_url=target.target_url,
            extraction_mode="post",
            extraction_config_id=payload.stage_configs.discover_config_id,
        )
        stage1_finished = datetime.now(UTC)
        found = (job1.result or {}).get("candidate_count")
        stage_progress.job_1 = PipelineStage1Progress(
            found=found,
            new=(job1.result or {}).get("extracted_row_count"),
            existing=0,
            duration=_format_duration(stage1_started, stage1_finished),
        )
        if job1.error or job1.status == "failed":
            errors.append(job1.error or "Job 1 failed")

        stage2_started = datetime.now(UTC)
        job2 = _run_stage(
            payload=payload,
            target_url=target.target_url,
            extraction_mode="caption",
            extraction_config_id=payload.stage_configs.caption_config_id,
        )
        stage2_finished = datetime.now(UTC)
        processed_total += int((job2.result or {}).get("extracted_row_count") or 0)
        stage_progress.job_2 = PipelineStage2Progress(
            processed=(job2.result or {}).get("extracted_row_count"),
            succeeded=1 if job2.status == "succeeded" else 0,
            failed=1 if job2.error or job2.status == "failed" else 0,
            duration=_format_duration(stage2_started, stage2_finished),
        )
        if job2.error or job2.status == "failed":
            errors.append(job2.error or "Job 2 failed")

        if payload.stage_configs.comments_enabled and payload.stage_configs.comments_config_id is not None:
            stage3_started = datetime.now(UTC)
            job3 = _run_stage(
                payload=payload,
                target_url=target.target_url,
                extraction_mode="comment",
                extraction_config_id=payload.stage_configs.comments_config_id,
            )
            stage3_finished = datetime.now(UTC)
            processed_total += int((job3.result or {}).get("extracted_row_count") or 0)
            stage_progress.job_3 = PipelineStage3Progress(
                processed=(job3.result or {}).get("extracted_row_count"),
                collected_comments=(job3.result or {}).get("extracted_row_count"),
                failed=1 if job3.error or job3.status == "failed" else 0,
                duration=_format_duration(stage3_started, stage3_finished),
            )
            if job3.error or job3.status == "failed":
                errors.append(job3.error or "Job 3 failed")

    except (ValueError, WorkerClientError) as exc:
        pipeline_store.mark_error(payload.platform, str(exc))
        raise

    finished_at = datetime.now(UTC)
    error_message = " | ".join(errors) if errors else None
    status = "failed" if errors else "succeeded"
    summary = PipelineExecutionSummary(
        job_id=uuid4(),
        execution_type="manual_once",
        job_type="full_pipeline",
        target_account=f"{target.label} (@{target.username})",
        status=status,
        started_at=started_at,
        finished_at=finished_at,
        duration=_format_duration(started_at, finished_at),
        error_message=error_message,
        found=found,
        new=stage_progress.job_1.new if stage_progress.job_1 else None,
        processed=processed_total,
        failed=len(errors),
        stage_progress=stage_progress,
    )
    pipeline_store.mark_manual_activity(payload.platform, "Run Full Pipeline Once selesai.")
    return pipeline_store.record_execution(
        payload.platform,
        summary,
        retry_kind="full-pipeline-once",
        retry_payload=payload,
    )
