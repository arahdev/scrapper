from __future__ import annotations

from datetime import datetime

from app.features.pipeline.schemas import (
    PipelineActionRequest,
    PipelineExecutionSummary,
    PipelineStage1Progress,
    PipelineStage2Progress,
    PipelineStage3Progress,
    PipelineStage4Progress,
    PipelineStageProgress,
)
from app.features.targets.schemas import SocialTargetAccountResponse


def format_duration(started_at: datetime, finished_at: datetime) -> str:
    total_seconds = max(0, int((finished_at - started_at).total_seconds()))
    minutes, seconds = divmod(total_seconds, 60)
    hours, minutes = divmod(minutes, 60)
    if hours > 0:
        return f"{hours}j {minutes}m"
    if minutes > 0:
        return f"{minutes}m {seconds}d"
    return f"{seconds}d"


def build_running_execution_summary(
    *,
    job_id,
    cycle_id=None,
    target: SocialTargetAccountResponse,
    job_type: str,
    started_at: datetime,
    target_account_id: int | None = None,
    assigned_worker: str | None = None,
    execution_type: str = "manual_once",
    status: str = "running",
    stage_progress: PipelineStageProgress | None = None,
) -> PipelineExecutionSummary:
    return PipelineExecutionSummary(
        job_id=job_id,
        cycle_id=cycle_id,
        execution_type=execution_type,
        job_type=job_type,
        target_account_id=target_account_id if target_account_id is not None else target.id,
        target_account=f"{target.label} (@{target.username})",
        assigned_worker=assigned_worker,
        status=status,
        started_at=started_at,
        finished_at=None,
        duration=None,
        error_message=None,
        found=None,
        new=None,
        processed=0,
        failed=0,
        stage_progress=stage_progress,
    )


def stage1_progress(*, found: int | None = None, new: int | None = None, existing: int | None = None, duration: str | None = None):
    return PipelineStage1Progress(found=found, new=new, existing=existing, duration=duration)


def stage2_progress(*, processed: int | None = None, succeeded: int | None = None, failed: int | None = None, duration: str | None = None):
    return PipelineStage2Progress(processed=processed, succeeded=succeeded, failed=failed, duration=duration)


def stage3_progress(
    *,
    processed: int | None = None,
    collected_comments: int | None = None,
    failed: int | None = None,
    duration: str | None = None,
    last_stop_reason: str | None = None,
    last_performed_scrolls: int | None = None,
    last_max_scroll: int | None = None,
    last_target_comment_count: int | None = None,
):
    return PipelineStage3Progress(
        processed=processed,
        collected_comments=collected_comments,
        failed=failed,
        duration=duration,
        last_stop_reason=last_stop_reason,
        last_performed_scrolls=last_performed_scrolls,
        last_max_scroll=last_max_scroll,
        last_target_comment_count=last_target_comment_count,
    )


def stage4_progress(
    *,
    candidates_found: int | None = None,
    processable_candidates: int | None = None,
    deferred_candidates: int | None = None,
    batch_size: int | None = None,
    total_batches: int | None = None,
    batches_completed: int | None = None,
    processed: int | None = None,
    enriched: int | None = None,
    skipped: int | None = None,
    failed: int | None = None,
):
    return PipelineStage4Progress(
        candidates_found=candidates_found,
        processable_candidates=processable_candidates,
        deferred_candidates=deferred_candidates,
        batch_size=batch_size,
        total_batches=total_batches,
        batches_completed=batches_completed,
        processed=processed,
        enriched=enriched,
        skipped=skipped,
        failed=failed,
    )
