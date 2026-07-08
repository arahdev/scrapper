from datetime import UTC, datetime
from uuid import UUID, uuid4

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
from app.repositories.content_repository import (
    finalize_comment_crawl,
    list_content_urls,
    list_due_comment_contents,
    list_due_detail_contents,
    mark_detail_crawl_failed,
    upsert_comments,
    upsert_discovered_posts,
    upsert_post_details,
)
from app.repositories.extraction_config_repository import get_extraction_config
from app.services.job_executor import run_platform_job
from app.repositories.pipeline_repository import pipeline_store
from app.repositories.target_account_repository import (
    get_social_target_account,
    list_social_target_accounts,
    update_target_account_last_crawled_at,
)
from app.clients.worker_client import WorkerClientError

MAX_COMMENT_CRAWL_TARGET = 1000
DEFAULT_INCREMENTAL_EXISTING_LIMIT = 15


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

    raise ValueError("Pilih registered target account untuk Run Once.")


def _run_stage(
    *,
    payload: PipelineActionRequest,
    target_url: str,
    extraction_mode: ExtractionMode,
    extraction_config_id,
    target_account_id=None,
    execution_options: dict[str, object] | None = None,
):
    return run_platform_job(
        account_id=payload.account_id,
        service=payload.platform,
        target_url=target_url,
        extraction_mode=extraction_mode,
        extraction_config_id=extraction_config_id,
        target_account_id=target_account_id,
        execution_options=execution_options,
    )


def _target_account_id_for_persistence(
    payload: PipelineActionRequest,
    target: SocialTargetAccountResponse,
) -> UUID | None:
    return payload.target_account_id if payload.target_account_id == target.id else None


def _discover_execution_options(
    payload: PipelineActionRequest,
    target: SocialTargetAccountResponse,
    *,
    target_account_id: UUID | None,
) -> dict[str, object]:
    crawl_settings = payload.crawl_settings
    if target.last_crawled_at is None:
        return {
            "max_scroll": crawl_settings.max_scroll,
            "max_posts": payload.initial_limits.max_posts,
            "stop_after_no_new_items": crawl_settings.stop_after_no_new_items,
            "min_delay": crawl_settings.min_delay,
            "max_delay": crawl_settings.max_delay,
        }

    execution_options: dict[str, object] = {
        "max_scroll": crawl_settings.max_scroll,
        "max_new_posts": payload.incremental_limits.max_posts,
        "stop_after_existing_items": DEFAULT_INCREMENTAL_EXISTING_LIMIT,
        "stop_after_no_new_items": crawl_settings.stop_after_no_new_items,
        "min_delay": crawl_settings.min_delay,
        "max_delay": crawl_settings.max_delay,
    }
    if target_account_id is not None:
        execution_options["known_post_urls"] = list_content_urls(
            payload.platform,
            target_account_id=target_account_id,
        )
    return execution_options


def _followup_content_limit(processed_count: int | None) -> int:
    if processed_count is None or processed_count <= 0:
        return 0
    return processed_count


def _pipeline_followup_limit(payload: PipelineActionRequest, processed_count: int | None) -> int:
    baseline = payload.incremental_limits.max_posts
    discovered = _followup_content_limit(processed_count)
    return max(discovered, baseline)


def _comment_execution_options(
    payload: PipelineActionRequest,
    target: SocialTargetAccountResponse,
    *,
    comment_count: int | None,
) -> dict[str, object]:
    crawl_settings = payload.crawl_settings
    return {
        "auto_scroll_comments": True,
        "target_comment_count": (
            min(int(comment_count), MAX_COMMENT_CRAWL_TARGET)
            if comment_count is not None
            else None
        ),
        "max_scroll": crawl_settings.max_scroll,
        "stop_after_no_new_items": crawl_settings.stop_after_no_new_items,
        "min_delay": crawl_settings.min_delay,
        "max_delay": crawl_settings.max_delay,
    }


def _persist_execution(
    *,
    platform: str,
    summary: PipelineExecutionSummary,
    payload: PipelineActionRequest,
    retry_kind: str,
) -> PipelineExecutionSummary:
    return pipeline_store.record_execution(
        platform,
        summary,
        retry_kind=retry_kind,
        retry_payload=payload,
    )


def _build_running_execution_summary(
    *,
    job_id,
    payload: PipelineActionRequest,
    target: SocialTargetAccountResponse,
    job_type: str,
    started_at: datetime,
    stage_progress: PipelineStageProgress | None = None,
) -> PipelineExecutionSummary:
    return PipelineExecutionSummary(
        job_id=job_id,
        execution_type="manual_once",
        job_type=job_type,
        target_account=f"{target.label} (@{target.username})",
        status="running",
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


def execute_discover_once(payload: PipelineActionRequest) -> PipelineExecutionSummary:
    started_at = datetime.now(UTC)
    targets = _resolve_targets(payload)
    target = targets[0]
    target_account_id = _target_account_id_for_persistence(payload, target)
    execution_id = uuid4()
    summary = _build_running_execution_summary(
        job_id=execution_id,
        payload=payload,
        target=target,
        job_type="post",
        started_at=started_at,
        stage_progress=PipelineStageProgress(job_1=PipelineStage1Progress()),
    )
    _persist_execution(
        platform=payload.platform,
        summary=summary,
        payload=payload,
        retry_kind="discover-once",
    )

    try:
        stage_started_at = datetime.now(UTC)
        job = _run_stage(
            payload=payload,
            target_url=target.target_url,
            extraction_mode="post",
            extraction_config_id=payload.stage_configs.discover_config_id,
            target_account_id=payload.target_account_id,
            execution_options=_discover_execution_options(
                payload,
                target,
                target_account_id=target_account_id,
            ),
        )
        persist_metrics = upsert_discovered_posts(
            platform=payload.platform,
            target_account_id=target_account_id,
            rows=(job.result or {}).get("raw_rows") or [],
        )
        if job.status == "succeeded" and payload.target_account_id == target.id:
            update_target_account_last_crawled_at(target.id, platform=payload.platform)
        stage_finished_at = datetime.now(UTC)
    except (ValueError, WorkerClientError) as exc:
        pipeline_store.mark_error(payload.platform, str(exc))
        failed_at = datetime.now(UTC)
        summary = summary.model_copy(
            update={
                "status": "failed",
                "finished_at": failed_at,
                "duration": _format_duration(started_at, failed_at),
                "error_message": str(exc),
                "failed": 1,
            }
        )
        _persist_execution(
            platform=payload.platform,
            summary=summary,
            payload=payload,
            retry_kind="discover-once",
        )
        raise

    finished_at = datetime.now(UTC)
    failed = 1 if job.error or job.status == "failed" else 0
    summary = summary.model_copy(
        update={
            "status": job.status,
            "finished_at": finished_at,
            "duration": _format_duration(started_at, finished_at),
            "error_message": job.error,
            "found": (job.result or {}).get("candidate_count"),
            "new": persist_metrics["new"],
            "processed": persist_metrics["processed"],
            "failed": failed,
            "stage_progress": PipelineStageProgress(
                job_1=PipelineStage1Progress(
                    found=(job.result or {}).get("candidate_count"),
                    new=persist_metrics["new"],
                    existing=persist_metrics["existing"],
                    duration=_format_duration(stage_started_at, stage_finished_at),
                )
            ),
        }
    )
    pipeline_store.mark_manual_activity(payload.platform, "Run Discover Once selesai.")
    return _persist_execution(
        platform=payload.platform,
        summary=summary,
        payload=payload,
        retry_kind="discover-once",
    )


def _run_full_pipeline_once(
    payload: PipelineActionRequest,
    *,
    execution_id,
    started_at: datetime,
) -> PipelineExecutionSummary:
    targets = _resolve_targets(payload)
    target = targets[0]

    stage_progress = PipelineStageProgress()
    errors: list[str] = []
    found = None
    processed_total = 0
    target_account_id = _target_account_id_for_persistence(payload, target)
    summary = _build_running_execution_summary(
        job_id=execution_id,
        payload=payload,
        target=target,
        job_type="full_pipeline",
        started_at=started_at,
        stage_progress=stage_progress,
    )
    _persist_execution(
        platform=payload.platform,
        summary=summary,
        payload=payload,
        retry_kind="full-pipeline-once",
    )

    try:
        stage1_started = datetime.now(UTC)
        job1 = _run_stage(
            payload=payload,
            target_url=target.target_url,
            extraction_mode="post",
            extraction_config_id=payload.stage_configs.discover_config_id,
            target_account_id=payload.target_account_id,
            execution_options=_discover_execution_options(
                payload,
                target,
                target_account_id=target_account_id,
            ),
        )
        stage1_metrics = upsert_discovered_posts(
            platform=payload.platform,
            target_account_id=target_account_id,
            rows=(job1.result or {}).get("raw_rows") or [],
        )
        stage1_finished = datetime.now(UTC)
        found = (job1.result or {}).get("candidate_count")
        stage_progress.job_1 = PipelineStage1Progress(
            found=found,
            new=stage1_metrics["new"],
            existing=stage1_metrics["existing"],
            duration=_format_duration(stage1_started, stage1_finished),
        )
        summary = summary.model_copy(
            update={
                "found": found,
                "new": stage1_metrics["new"],
                "processed": processed_total,
                "failed": len(errors),
                "stage_progress": stage_progress,
            }
        )
        _persist_execution(
            platform=payload.platform,
            summary=summary,
            payload=payload,
            retry_kind="full-pipeline-once",
        )
        if job1.error or job1.status == "failed":
            errors.append(job1.error or "Job 1 failed")

        stage2_started = datetime.now(UTC)
        stage2_processed = 0
        stage2_succeeded = 0
        stage2_failed = 0
        followup_limit = _pipeline_followup_limit(payload, stage1_metrics["processed"])
        due_detail_contents = (
            list_due_detail_contents(
                payload.platform,
                limit=followup_limit,
                target_account_id=target_account_id,
            )
            if target_account_id is not None and followup_limit > 0
            else []
        )
        if payload.stage_configs.caption_config_id is not None:
            for content in due_detail_contents:
                job2 = _run_stage(
                    payload=payload,
                    target_url=content["content_url"],
                    extraction_mode="caption",
                    extraction_config_id=payload.stage_configs.caption_config_id,
                    target_account_id=payload.target_account_id,
                )
                rows = (job2.result or {}).get("raw_rows") or []
                row = rows[0] if rows else {}
                if row:
                    metrics = upsert_post_details(
                        platform=payload.platform,
                        target_account_id=target_account_id,
                        row=row,
                    )
                else:
                    mark_detail_crawl_failed(
                        platform=payload.platform,
                        content_id=content["id"],
                    )
                    metrics = {"processed": 1, "succeeded": 0, "failed": 1}
                stage2_processed += metrics["processed"]
                stage2_succeeded += metrics["succeeded"]
                stage2_failed += metrics["failed"]
                if (job2.error or job2.status == "failed") and not row:
                    mark_detail_crawl_failed(
                        platform=payload.platform,
                        content_id=content["id"],
                    )
                if job2.error or job2.status == "failed":
                    errors.append(job2.error or f"Job 2 failed for {content['content_url']}")
        stage2_finished = datetime.now(UTC)
        processed_total += stage2_processed
        stage_progress.job_2 = PipelineStage2Progress(
            processed=stage2_processed,
            succeeded=stage2_succeeded,
            failed=stage2_failed,
            duration=_format_duration(stage2_started, stage2_finished),
        )
        summary = summary.model_copy(
            update={
                "found": found,
                "new": stage1_metrics["new"],
                "processed": processed_total,
                "failed": len(errors) + stage2_failed,
                "stage_progress": stage_progress,
            }
        )
        _persist_execution(
            platform=payload.platform,
            summary=summary,
            payload=payload,
            retry_kind="full-pipeline-once",
        )

        if payload.stage_configs.comments_enabled and payload.stage_configs.comments_config_id is not None:
            comment_config = get_extraction_config(
                payload.stage_configs.comments_config_id,
                payload.platform,
            )
            label_map = {
                column.source_path: column.label for column in (comment_config.columns if comment_config else [])
            }
            stage3_started = datetime.now(UTC)
            stage3_processed = 0
            stage3_collected = 0
            stage3_failed = 0
            due_comment_contents = (
                list_due_comment_contents(
                    payload.platform,
                    limit=followup_limit,
                    target_account_id=target_account_id,
                )
                if target_account_id is not None and followup_limit > 0
                else []
            )
            for content in due_comment_contents:
                job3 = _run_stage(
                    payload=payload,
                    target_url=content["content_url"],
                    extraction_mode="comment",
                    extraction_config_id=payload.stage_configs.comments_config_id,
                    target_account_id=payload.target_account_id,
                    execution_options=_comment_execution_options(
                        payload,
                        target,
                        comment_count=content["comment_count"],
                    ),
                )
                metrics = upsert_comments(
                    platform=payload.platform,
                    content_id=content["id"],
                    rows=(job3.result or {}).get("raw_rows") or [],
                    label_map=label_map,
                )
                finalize_comment_crawl(
                    platform=payload.platform,
                    content_id=content["id"],
                    collected_comments=metrics["collected_comments"],
                    target_comments=content["comment_count"],
                    status_reason=((job3.result or {}).get("scroll_plan") or {}).get("stop_reason"),
                )
                stage3_processed += metrics["processed"]
                stage3_collected += metrics["collected_comments"]
                stage3_failed += metrics["failed"]
                if job3.error or job3.status == "failed":
                    errors.append(job3.error or f"Job 3 failed for {content['content_url']}")
            stage3_finished = datetime.now(UTC)
            processed_total += stage3_processed
            stage_progress.job_3 = PipelineStage3Progress(
                processed=stage3_processed,
                collected_comments=stage3_collected,
                failed=stage3_failed,
                duration=_format_duration(stage3_started, stage3_finished),
            )
            summary = summary.model_copy(
                update={
                    "found": found,
                    "new": stage1_metrics["new"],
                    "processed": processed_total,
                    "failed": len(errors) + stage2_failed + stage3_failed,
                    "stage_progress": stage_progress,
                }
            )
            _persist_execution(
                platform=payload.platform,
                summary=summary,
                payload=payload,
                retry_kind="full-pipeline-once",
            )

    except (ValueError, WorkerClientError) as exc:
        pipeline_store.mark_error(payload.platform, str(exc))
        failed_at = datetime.now(UTC)
        summary = summary.model_copy(
            update={
                "status": "failed",
                "finished_at": failed_at,
                "duration": _format_duration(started_at, failed_at),
                "error_message": str(exc),
                "processed": processed_total,
                "failed": max(1, len(errors)),
                "stage_progress": stage_progress,
            }
        )
        _persist_execution(
            platform=payload.platform,
            summary=summary,
            payload=payload,
            retry_kind="full-pipeline-once",
        )
        raise

    if not errors and payload.target_account_id == target.id:
        update_target_account_last_crawled_at(target.id, platform=payload.platform)

    finished_at = datetime.now(UTC)
    error_message = " | ".join(errors) if errors else None
    status = "failed" if errors else "succeeded"
    summary = summary.model_copy(
        update={
            "status": status,
            "finished_at": finished_at,
            "duration": _format_duration(started_at, finished_at),
            "error_message": error_message,
            "found": found,
            "new": stage_progress.job_1.new if stage_progress.job_1 else None,
            "processed": processed_total,
            "failed": len(errors),
            "stage_progress": stage_progress,
        }
    )
    pipeline_store.mark_manual_activity(payload.platform, "Run Full Pipeline Once selesai.")
    return _persist_execution(
        platform=payload.platform,
        summary=summary,
        payload=payload,
        retry_kind="full-pipeline-once",
    )


def execute_full_pipeline_once(payload: PipelineActionRequest) -> PipelineExecutionSummary:
    return _run_full_pipeline_once(
        payload,
        execution_id=uuid4(),
        started_at=datetime.now(UTC),
    )


def submit_full_pipeline_once(payload: PipelineActionRequest) -> PipelineExecutionSummary:
    started_at = datetime.now(UTC)
    targets = _resolve_targets(payload)
    target = targets[0]
    summary = _build_running_execution_summary(
        job_id=uuid4(),
        payload=payload,
        target=target,
        job_type="full_pipeline",
        started_at=started_at,
        stage_progress=PipelineStageProgress(),
    )
    _persist_execution(
        platform=payload.platform,
        summary=summary,
        payload=payload,
        retry_kind="full-pipeline-once",
    )
    pipeline_store.mark_manual_activity(payload.platform, "Run Full Pipeline Once sedang berjalan.")
    return summary


def continue_full_pipeline_once(payload: PipelineActionRequest, execution_id, started_at: datetime) -> None:
    _run_full_pipeline_once(
        payload,
        execution_id=execution_id,
        started_at=started_at,
    )
