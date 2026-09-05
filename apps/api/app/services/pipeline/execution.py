from __future__ import annotations

from datetime import UTC, datetime
from typing import Any
from uuid import UUID, uuid4

from app.clients.worker_client import WorkerClientError
from app.config import settings
from app.repositories.content_repository import (
    finalize_comment_crawl,
    list_existing_content_urls,
    list_due_comment_contents,
    list_due_detail_contents,
    mark_detail_crawl_failed,
    normalize_content_url,
    upsert_comments,
    upsert_discovered_posts,
    upsert_post_details,
)
from app.repositories.extraction_config_repository import get_extraction_config
from app.repositories.pipeline_repository import pipeline_store
from app.repositories.target_account_repository import (
    get_social_target_account,
    list_social_target_accounts,
    update_target_account_last_crawled_at,
)
from app.features.jobs.schemas import ExtractionMode
from app.features.jobs.service import run_platform_job
from app.features.pipeline.schemas import PipelineActionRequest, PipelineExecutionSummary, PipelineStageProgress
from app.features.targets.schemas import SocialTargetAccountResponse
from app.services.pipeline.helpers import (
    build_running_execution_summary,
    format_duration,
    stage1_progress,
    stage2_progress,
    stage3_progress,
    stage5_progress,
    stage6_progress,
    stage7_progress,
)

DEFAULT_INCREMENTAL_EXISTING_LIMIT = 15


def resolve_targets(payload: PipelineActionRequest) -> list[SocialTargetAccountResponse]:
    if payload.target_account_ids:
        targets: list[SocialTargetAccountResponse] = []
        seen_target_ids: set[int] = set()
        for target_account_id in payload.target_account_ids:
            if target_account_id in seen_target_ids:
                continue
            seen_target_ids.add(target_account_id)
            target = get_social_target_account(target_account_id, payload.platform)
            if target is None:
                raise ValueError("Social target account not found")
            targets.append(target)
        return targets

    if payload.target_scope == "all_active_targets":
        targets = list_social_target_accounts(payload.platform)
        if not targets:
            raise ValueError("Belum ada active target account untuk Auto Pipeline.")
        return targets

    raise ValueError("Pilih minimal satu registered target account.")


def payload_for_target(payload: PipelineActionRequest, target_account_id: int) -> PipelineActionRequest:
    return payload.model_copy(
        update={
            "target_scope": "specific_target",
            "target_account_id": target_account_id,
            "target_account_ids": [target_account_id],
        }
    )


def run_stage(
    *,
    payload: PipelineActionRequest,
    target_url: str,
    extraction_mode: ExtractionMode,
    extraction_config_id,
    pipeline_job_id=None,
    target_account_id=None,
    execution_options: dict[str, object] | None = None,
):
    worker_execution_options = dict(execution_options or {})
    worker_execution_options["include_processing_rows"] = True
    return run_platform_job(
        account_id=payload.account_id,
        service=payload.platform,
        target_url=target_url,
        extraction_mode=extraction_mode,
        extraction_config_id=extraction_config_id,
        pipeline_job_id=pipeline_job_id,
        target_account_id=target_account_id,
        execution_options=worker_execution_options,
    )


def target_account_id_for_persistence(target: SocialTargetAccountResponse) -> int | None:
    return target.id


def discover_execution_options(
    payload: PipelineActionRequest,
    target: SocialTargetAccountResponse,
    *,
    target_account_id: int | None,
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
        "max_posts": payload.incremental_limits.max_posts + DEFAULT_INCREMENTAL_EXISTING_LIMIT,
        "stop_after_no_new_items": crawl_settings.stop_after_no_new_items,
        "min_delay": crawl_settings.min_delay,
        "max_delay": crawl_settings.max_delay,
    }
    return execution_options


def _result_rows(result: dict[str, Any] | None) -> list[dict[str, Any]]:
    if not result:
        return []
    return list(result.get("processing_rows") or result.get("raw_rows") or [])


def _new_discovered_rows(
    *,
    platform: str,
    target_account_id: int | None,
    rows: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], int]:
    post_urls = [normalize_content_url(platform, row.get("post_url")) for row in rows]
    existing_urls = list_existing_content_urls(
        platform,
        post_urls,
        target_account_id=target_account_id,
    )
    if not existing_urls:
        return rows, 0
    new_rows = [
        row
        for row in rows
        if normalize_content_url(platform, row.get("post_url")) not in existing_urls
    ]
    return new_rows, len(rows) - len(new_rows)


def followup_content_limit(processed_count: int | None) -> int:
    if processed_count is None or processed_count <= 0:
        return 0
    return processed_count


def pipeline_followup_limit(payload: PipelineActionRequest, processed_count: int | None) -> int:
    baseline = payload.incremental_limits.max_posts
    discovered = followup_content_limit(processed_count)
    return max(discovered, baseline)


def comment_execution_options(
    payload: PipelineActionRequest,
    *,
    comment_count: int | None,
) -> dict[str, object]:
    crawl_settings = payload.crawl_settings
    return {
        "auto_scroll_comments": True,
        "target_comment_count": (
            min(int(comment_count), settings.pipeline_max_comment_crawl_target)
            if comment_count is not None
            else None
        ),
        "max_scroll": crawl_settings.max_scroll,
        "stop_after_no_new_items": crawl_settings.stop_after_no_new_items,
        "min_delay": crawl_settings.min_delay,
        "max_delay": crawl_settings.max_delay,
    }


def persist_execution(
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


def _record_failed_execution(
    *,
    payload: PipelineActionRequest,
    summary: PipelineExecutionSummary,
    started_at: datetime,
    retry_kind: str,
    error: Exception,
    processed_total: int | None = None,
    stage_progress: PipelineStageProgress | None = None,
    mark_platform_error: bool = True,
) -> PipelineExecutionSummary:
    if mark_platform_error:
        pipeline_store.mark_error(payload.platform, str(error))
    failed_at = datetime.now(UTC)
    failed_summary = summary.model_copy(
        update={
            "status": "failed",
            "finished_at": failed_at,
            "duration": format_duration(started_at, failed_at),
            "error_message": str(error),
            "processed": processed_total if processed_total is not None else summary.processed,
            "failed": max(1, summary.failed or 0),
            "stage_progress": stage_progress or summary.stage_progress,
        }
    )
    return persist_execution(
        platform=payload.platform,
        summary=failed_summary,
        payload=payload,
        retry_kind=retry_kind,
    )


def _run_stage1_discover(
    payload: PipelineActionRequest,
    target: SocialTargetAccountResponse,
    *,
    pipeline_job_id=None,
    target_account_id: int | None,
) -> tuple[object, dict[str, int], int | None, datetime, datetime]:
    stage_started_at = datetime.now(UTC)
    job = run_stage(
        payload=payload,
        target_url=target.target_url,
        extraction_mode="post",
        extraction_config_id=payload.stage_configs.discover_config_id,
        pipeline_job_id=pipeline_job_id,
        target_account_id=target_account_id,
        execution_options=discover_execution_options(
            payload,
            target,
            target_account_id=target_account_id,
        ),
    )
    discovered_rows = _result_rows(job.result)
    new_rows, prechecked_existing = _new_discovered_rows(
        platform=payload.platform,
        target_account_id=target_account_id,
        rows=discovered_rows,
    )
    persist_metrics = upsert_discovered_posts(
        platform=payload.platform,
        target_account_id=target_account_id,
        rows=new_rows,
    )
    persist_metrics["processed"] += prechecked_existing
    persist_metrics["existing"] += prechecked_existing
    if job.status == "succeeded" and target_account_id == target.id:
        update_target_account_last_crawled_at(target.id, platform=payload.platform)
    stage_finished_at = datetime.now(UTC)
    found = (job.result or {}).get("candidate_count")
    return job, persist_metrics, found, stage_started_at, stage_finished_at


def _run_stage2_details(
    payload: PipelineActionRequest,
    *,
    pipeline_job_id=None,
    target_account_id: int | None,
    followup_limit: int,
) -> tuple[int, int, int, list[str], datetime, datetime]:
    stage_started = datetime.now(UTC)
    processed = 0
    succeeded = 0
    failed = 0
    errors: list[str] = []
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
            job = run_stage(
                payload=payload,
                target_url=content["content_url"],
                extraction_mode="caption",
                extraction_config_id=payload.stage_configs.caption_config_id,
                pipeline_job_id=pipeline_job_id,
                target_account_id=target_account_id,
            )
            rows = _result_rows(job.result)
            row = rows[0] if rows else {}
            if row:
                metrics = upsert_post_details(
                    platform=payload.platform,
                    target_account_id=target_account_id,
                    row=row,
                )
            else:
                mark_detail_crawl_failed(platform=payload.platform, content_id=content["id"])
                metrics = {"processed": 1, "succeeded": 0, "failed": 1}
            processed += metrics["processed"]
            succeeded += metrics["succeeded"]
            failed += metrics["failed"]
            if (job.error or job.status == "failed") and not row:
                mark_detail_crawl_failed(platform=payload.platform, content_id=content["id"])
            if job.error or job.status == "failed":
                errors.append(job.error or f"Job 2 failed for {content['content_url']}")
    stage_finished = datetime.now(UTC)
    return processed, succeeded, failed, errors, stage_started, stage_finished


def _run_stage3_comments(
    payload: PipelineActionRequest,
    *,
    pipeline_job_id=None,
    target_account_id: int | None,
    comments_crawl_mode: str | None,
    comments_min_count: int | None,
    followup_limit: int,
) -> tuple[int, int, int, list[str], datetime, datetime, dict[str, int | str | None]]:
    comment_config = get_extraction_config(
        payload.stage_configs.comments_config_id,
        payload.platform,
    )
    label_map = {
        column.source_path: column.label for column in (comment_config.columns if comment_config else [])
    }
    stage_started = datetime.now(UTC)
    processed = 0
    collected = 0
    failed = 0
    errors: list[str] = []
    last_scroll_plan: dict[str, int | str | None] = {}
    due_comment_contents = (
        list_due_comment_contents(
            payload.platform,
            limit=followup_limit,
            target_account_id=target_account_id,
            comments_crawl_mode=comments_crawl_mode,
            comments_min_count=comments_min_count,
        )
        if target_account_id is not None and followup_limit > 0
        else []
    )
    for content in due_comment_contents:
        job = run_stage(
            payload=payload,
            target_url=content["content_url"],
            extraction_mode="comment",
            extraction_config_id=payload.stage_configs.comments_config_id,
            pipeline_job_id=pipeline_job_id,
            target_account_id=target_account_id,
            execution_options=comment_execution_options(payload, comment_count=content["comment_count"]),
        )
        scroll_plan = (job.result or {}).get("scroll_plan") or {}
        last_scroll_plan = {
            "stop_reason": str(scroll_plan.get("stop_reason")) if scroll_plan.get("stop_reason") is not None else None,
            "performed_scrolls": (
                int(scroll_plan.get("performed_scrolls"))
                if scroll_plan.get("performed_scrolls") is not None
                else None
            ),
            "max_scroll": (
                int(scroll_plan.get("max_scroll")) if scroll_plan.get("max_scroll") is not None else None
            ),
            "target_comment_count": (
                int(scroll_plan.get("target_comment_count"))
                if scroll_plan.get("target_comment_count") is not None
                else None
            ),
        }
        metrics = upsert_comments(
            platform=payload.platform,
            content_id=content["id"],
            rows=_result_rows(job.result),
            label_map=label_map,
        )
        finalize_comment_crawl(
            platform=payload.platform,
            content_id=content["id"],
            collected_comments=metrics["collected_comments"],
            target_comments=content["comment_count"],
            status_reason=((job.result or {}).get("scroll_plan") or {}).get("stop_reason"),
        )
        processed += metrics["processed"]
        collected += metrics["collected_comments"]
        failed += metrics["failed"]
        if job.error or job.status == "failed":
            errors.append(job.error or f"Job 3 failed for {content['content_url']}")
    stage_finished = datetime.now(UTC)
    return processed, collected, failed, errors, stage_started, stage_finished, last_scroll_plan


def execute_discover_once(payload: PipelineActionRequest) -> PipelineExecutionSummary:
    started_at = datetime.now(UTC)
    target = resolve_targets(payload)[0]
    target_account_id = target_account_id_for_persistence(target)
    execution_id = uuid4()
    summary = build_running_execution_summary(
        job_id=execution_id,
        target=target,
        job_type="post",
        started_at=started_at,
        target_account_id=target_account_id,
        execution_type="manual_once",
        stage_progress=PipelineStageProgress(job_1=stage1_progress()),
    )


def try_finalize_pipeline_cycle(cycle_id: UUID | None, platform: str) -> PipelineExecutionSummary | None:
    if cycle_id is None:
        return None
    summary = pipeline_store.create_cycle_content_enrichment_execution(
        cycle_id=cycle_id,
        platform=platform,
    )
    if summary is None:
        return None
    from app.tasks.content_enrichment import enqueue_pipeline_content_enrichment

    enqueue_pipeline_content_enrichment(
        platform=platform,
        cycle_id=str(cycle_id),
        job_id=str(summary.job_id),
    )
    return summary
    persist_execution(
        platform=payload.platform,
        summary=summary,
        payload=payload,
        retry_kind="discover-once",
    )

    try:
        job, persist_metrics, found, stage_started_at, stage_finished_at = _run_stage1_discover(
            payload,
            target,
            pipeline_job_id=execution_id,
            target_account_id=target_account_id,
        )
    except (ValueError, WorkerClientError) as exc:
        _record_failed_execution(
            payload=payload,
            summary=summary.model_copy(update={"failed": 1}),
            started_at=started_at,
            retry_kind="discover-once",
            error=exc,
        )
        raise

    finished_at = datetime.now(UTC)
    failed = 1 if job.error or job.status == "failed" else 0
    summary = summary.model_copy(
        update={
            "status": job.status,
            "finished_at": finished_at,
            "duration": format_duration(started_at, finished_at),
            "error_message": job.error,
            "found": found,
            "new": persist_metrics["new"],
            "processed": persist_metrics["processed"],
            "failed": failed,
            "stage_progress": PipelineStageProgress(
                job_1=stage1_progress(
                    found=found,
                    new=persist_metrics["new"],
                    existing=persist_metrics["existing"],
                    duration=format_duration(stage_started_at, stage_finished_at),
                )
            ),
        }
    )
    pipeline_store.mark_manual_activity(payload.platform, "Run Discover Once selesai.")
    return persist_execution(
        platform=payload.platform,
        summary=summary,
        payload=payload,
        retry_kind="discover-once",
    )


def submit_discover_once(
    payload: PipelineActionRequest,
    *,
    assigned_worker: str | None = None,
) -> PipelineExecutionSummary:
    started_at = datetime.now(UTC)
    target = resolve_targets(payload)[0]
    summary = build_running_execution_summary(
        job_id=uuid4(),
        target=target,
        job_type="post",
        started_at=started_at,
        target_account_id=target.id,
        assigned_worker=assigned_worker,
        execution_type="manual_once",
        stage_progress=PipelineStageProgress(job_1=stage1_progress()),
        status="queued",
    )
    persist_execution(platform=payload.platform, summary=summary, payload=payload, retry_kind="discover-once")
    pipeline_store.mark_manual_activity(payload.platform, "Run Discover Once masuk queue.")
    return summary


def continue_discover_once(
    payload: PipelineActionRequest,
    execution_id,
    started_at: datetime,
    *,
    assigned_worker: str | None = None,
) -> PipelineExecutionSummary:
    execution_started_at = datetime.now(UTC)
    target = resolve_targets(payload)[0]
    target_account_id = target_account_id_for_persistence(target)
    summary = build_running_execution_summary(
        job_id=execution_id,
        target=target,
        job_type="post",
        started_at=execution_started_at,
        target_account_id=target_account_id,
        assigned_worker=assigned_worker,
        execution_type="manual_once",
        stage_progress=PipelineStageProgress(job_1=stage1_progress()),
    )
    persist_execution(
        platform=payload.platform,
        summary=summary,
        payload=payload,
        retry_kind="discover-once",
    )

    try:
        job, persist_metrics, found, stage_started_at, stage_finished_at = _run_stage1_discover(
            payload,
            target,
            pipeline_job_id=execution_id,
            target_account_id=target_account_id,
        )
    except (ValueError, WorkerClientError) as exc:
        _record_failed_execution(
            payload=payload,
            summary=summary.model_copy(update={"failed": 1}),
            started_at=execution_started_at,
            retry_kind="discover-once",
            error=exc,
        )
        raise

    finished_at = datetime.now(UTC)
    failed = 1 if job.error or job.status == "failed" else 0
    summary = summary.model_copy(
        update={
            "status": job.status,
            "finished_at": finished_at,
            "duration": format_duration(execution_started_at, finished_at),
            "error_message": job.error,
            "found": found,
            "new": persist_metrics["new"],
            "processed": persist_metrics["processed"],
            "failed": failed,
            "stage_progress": PipelineStageProgress(
                job_1=stage1_progress(
                    found=found,
                    new=persist_metrics["new"],
                    existing=persist_metrics["existing"],
                    duration=format_duration(stage_started_at, stage_finished_at),
                )
            ),
        }
    )
    pipeline_store.mark_manual_activity(payload.platform, "Run Discover Once selesai.")
    return persist_execution(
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
    assigned_worker: str | None = None,
    cycle_id: UUID | None = None,
    execution_type: str = "manual_once",
    mark_manual_activity: bool = True,
    mark_platform_error: bool = True,
) -> PipelineExecutionSummary:
    target = resolve_targets(payload)[0]
    stage_progress = PipelineStageProgress()
    errors: list[str] = []
    found = None
    processed_total = 0
    target_account_id = target_account_id_for_persistence(target)
    summary = build_running_execution_summary(
        job_id=execution_id,
        cycle_id=cycle_id,
        target=target,
        job_type="full_pipeline",
        started_at=started_at,
        target_account_id=target_account_id,
        assigned_worker=assigned_worker,
        execution_type=execution_type,
        stage_progress=stage_progress,
    )
    persist_execution(
        platform=payload.platform,
        summary=summary,
        payload=payload,
        retry_kind="full-pipeline-once",
    )

    try:
        job1, stage1_metrics, found, stage1_started, stage1_finished = _run_stage1_discover(
            payload,
            target,
            pipeline_job_id=execution_id,
            target_account_id=target_account_id,
        )
        stage_progress.job_1 = stage1_progress(
            found=found,
            new=stage1_metrics["new"],
            existing=stage1_metrics["existing"],
            duration=format_duration(stage1_started, stage1_finished),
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
        persist_execution(platform=payload.platform, summary=summary, payload=payload, retry_kind="full-pipeline-once")
        if job1.error or job1.status == "failed":
            errors.append(job1.error or "Job 1 failed")

        followup_limit = pipeline_followup_limit(payload, stage1_metrics["processed"])
        stage2_processed, stage2_succeeded, stage2_failed, stage2_errors, stage2_started, stage2_finished = _run_stage2_details(
            payload,
            pipeline_job_id=execution_id,
            target_account_id=target_account_id,
            followup_limit=followup_limit,
        )
        errors.extend(stage2_errors)
        processed_total += stage2_processed
        stage_progress.job_2 = stage2_progress(
            processed=stage2_processed,
            succeeded=stage2_succeeded,
            failed=stage2_failed,
            duration=format_duration(stage2_started, stage2_finished),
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
        persist_execution(platform=payload.platform, summary=summary, payload=payload, retry_kind="full-pipeline-once")

        if (
            payload.stage_configs.comments_enabled
            and target.comments_enabled
            and payload.stage_configs.comments_config_id is not None
        ):
            (
                stage3_processed,
                stage3_collected,
                stage3_failed,
                stage3_errors,
                stage3_started,
                stage3_finished,
                stage3_scroll_audit,
            ) = _run_stage3_comments(
                payload,
                pipeline_job_id=execution_id,
                target_account_id=target_account_id,
                comments_crawl_mode=target.comments_crawl_mode,
                comments_min_count=target.comments_min_count,
                followup_limit=followup_limit,
            )
            errors.extend(stage3_errors)
            processed_total += stage3_processed
            stage_progress.job_3 = stage3_progress(
                processed=stage3_processed,
                collected_comments=stage3_collected,
                failed=stage3_failed,
                duration=format_duration(stage3_started, stage3_finished),
                last_stop_reason=(
                    str(stage3_scroll_audit.get("stop_reason"))
                    if stage3_scroll_audit.get("stop_reason") is not None
                    else None
                ),
                last_performed_scrolls=(
                    int(stage3_scroll_audit.get("performed_scrolls"))
                    if stage3_scroll_audit.get("performed_scrolls") is not None
                    else None
                ),
                last_max_scroll=(
                    int(stage3_scroll_audit.get("max_scroll"))
                    if stage3_scroll_audit.get("max_scroll") is not None
                    else None
                ),
                last_target_comment_count=(
                    int(stage3_scroll_audit.get("target_comment_count"))
                    if stage3_scroll_audit.get("target_comment_count") is not None
                    else None
                ),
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
            persist_execution(platform=payload.platform, summary=summary, payload=payload, retry_kind="full-pipeline-once")

    except (ValueError, WorkerClientError) as exc:
        _record_failed_execution(
            payload=payload,
            summary=summary.model_copy(update={"failed": max(1, len(errors))}),
            started_at=started_at,
            retry_kind="full-pipeline-once",
            error=exc,
            processed_total=processed_total,
            stage_progress=stage_progress,
            mark_platform_error=mark_platform_error,
        )
        raise

    if not errors and target_account_id == target.id:
        update_target_account_last_crawled_at(target.id, platform=payload.platform)

    finished_at = datetime.now(UTC)
    error_message = " | ".join(errors) if errors else None
    status = "failed" if errors else "succeeded"
    summary = summary.model_copy(
        update={
            "status": status,
            "finished_at": finished_at,
            "duration": format_duration(started_at, finished_at),
            "error_message": error_message,
            "found": found,
            "new": stage_progress.job_1.new if stage_progress.job_1 else None,
            "processed": processed_total,
            "failed": len(errors),
            "stage_progress": stage_progress,
        }
    )
    if mark_manual_activity:
        pipeline_store.mark_manual_activity(payload.platform, "Run Full Pipeline Once selesai.")
    return persist_execution(platform=payload.platform, summary=summary, payload=payload, retry_kind="full-pipeline-once")



def execute_full_pipeline_once(payload: PipelineActionRequest) -> PipelineExecutionSummary:
    return _run_full_pipeline_once(payload, execution_id=uuid4(), started_at=datetime.now(UTC))


def execute_scheduled_full_pipeline(
    payload: PipelineActionRequest,
    *,
    assigned_worker: str | None = None,
) -> PipelineExecutionSummary:
    return _run_full_pipeline_once(
        payload,
        execution_id=uuid4(),
        started_at=datetime.now(UTC),
        assigned_worker=assigned_worker,
        execution_type="scheduled",
        mark_manual_activity=False,
        mark_platform_error=False,
    )


def submit_full_pipeline_once(
    payload: PipelineActionRequest,
    *,
    assigned_worker: str | None = None,
    cycle_id: UUID | None = None,
    execution_type: str = "manual_once",
    mark_manual_activity: bool = True,
) -> PipelineExecutionSummary:
    started_at = datetime.now(UTC)
    target = resolve_targets(payload)[0]
    summary = build_running_execution_summary(
        job_id=uuid4(),
        cycle_id=cycle_id,
        target=target,
        job_type="full_pipeline",
        started_at=started_at,
        target_account_id=target.id,
        assigned_worker=assigned_worker,
        execution_type=execution_type,
        stage_progress=PipelineStageProgress(),
        status="queued",
    )
    persist_execution(platform=payload.platform, summary=summary, payload=payload, retry_kind="full-pipeline-once")
    if mark_manual_activity:
        pipeline_store.mark_manual_activity(payload.platform, "Run Full Pipeline Once masuk queue.")
    return summary


def continue_full_pipeline_once(
    payload: PipelineActionRequest,
    execution_id,
    started_at: datetime,
    *,
    assigned_worker: str | None = None,
    cycle_id: UUID | None = None,
    execution_type: str = "manual_once",
    mark_manual_activity: bool = True,
) -> None:
    execution_started_at = datetime.now(UTC)
    try:
        _run_full_pipeline_once(
            payload,
            execution_id=execution_id,
            started_at=execution_started_at,
            assigned_worker=assigned_worker,
            cycle_id=cycle_id,
            execution_type=execution_type,
            mark_manual_activity=mark_manual_activity,
            mark_platform_error=execution_type != "scheduled",
        )
    finally:
        try_finalize_pipeline_cycle(cycle_id, payload.platform)


def try_finalize_comment_enrichment_cycle(
    cycle_id: UUID | None,
    platform: str,
    *,
    require_issue_detection: bool = True,
) -> PipelineExecutionSummary | None:
    if cycle_id is None or not settings.pipeline_comment_enrichment_enabled:
        return None
    summary = pipeline_store.create_cycle_comment_enrichment_execution(
        cycle_id=cycle_id,
        platform=platform,
        require_issue_detection=require_issue_detection,
    )
    if summary is None:
        return None
    from app.tasks.comment_enrichment import enqueue_pipeline_comment_enrichment

    try:
        enqueue_pipeline_comment_enrichment(
            platform=platform,
            cycle_id=str(cycle_id),
            job_id=str(summary.job_id),
        )
    except Exception as exc:
        finished_at = datetime.now(UTC)
        started_at = summary.started_at or finished_at
        pipeline_store.update_comment_enrichment_execution(
            job_id=summary.job_id,
            status="failed",
            stage_progress=PipelineStageProgress(
                job_6=stage6_progress(
                    selected=0,
                    processed=0,
                    failed=1,
                    pending=0,
                    progress_percentage=0,
                    current_step="completed",
                    run_mode="AUTO",
                )
            ),
            processed=0,
            failed=1,
            error_message=str(exc),
            finished_at=finished_at,
            duration=format_duration(started_at, finished_at),
        )
        raise
    return summary


def try_finalize_issue_metrics_cycle(cycle_id: UUID | None, platform: str) -> PipelineExecutionSummary | None:
    if cycle_id is None:
        return None
    summary = pipeline_store.create_cycle_issue_metrics_execution(
        cycle_id=cycle_id,
        platform=platform,
    )
    if summary is None:
        return None
    from app.tasks.issue_detection import enqueue_pipeline_issue_metrics_refresh

    try:
        enqueue_pipeline_issue_metrics_refresh(
            platform=platform,
            cycle_id=str(cycle_id),
            job_id=str(summary.job_id),
        )
    except Exception as exc:
        finished_at = datetime.now(UTC)
        started_at = summary.started_at or finished_at
        pipeline_store.update_issue_metrics_execution(
            job_id=summary.job_id,
            status="failed",
            stage_progress=PipelineStageProgress(
                job_7=stage7_progress(
                    processed_issues=0,
                    skipped=0,
                    failed=1,
                )
            ),
            processed=0,
            failed=1,
            error_message=str(exc),
            finished_at=finished_at,
            duration=format_duration(started_at, finished_at),
        )
        raise
    return summary


def try_finalize_issue_detection_cycle(cycle_id: UUID | None, platform: str) -> PipelineExecutionSummary | None:
    if cycle_id is None:
        return None
    if not settings.pipeline_issue_detection_enabled:
        return try_finalize_comment_enrichment_cycle(
            cycle_id,
            platform,
            require_issue_detection=False,
        )
    summary = pipeline_store.create_cycle_issue_detection_execution(
        cycle_id=cycle_id,
        platform=platform,
    )
    if summary is None:
        return None
    from app.tasks.issue_detection import enqueue_pipeline_issue_detection

    try:
        enqueue_pipeline_issue_detection(
            platform=platform,
            cycle_id=str(cycle_id),
            job_id=str(summary.job_id),
        )
    except Exception as exc:
        finished_at = datetime.now(UTC)
        started_at = summary.started_at or finished_at
        pipeline_store.update_issue_detection_execution(
            job_id=summary.job_id,
            status="failed",
            stage_progress=PipelineStageProgress(
                job_5=stage5_progress(
                    batch_size=settings.pipeline_issue_detection_batch_size,
                    processed=0,
                    failed=1,
                )
            ),
            processed=0,
            failed=1,
            error_message=str(exc),
            finished_at=finished_at,
            duration=format_duration(started_at, finished_at),
        )
        raise
    return summary
