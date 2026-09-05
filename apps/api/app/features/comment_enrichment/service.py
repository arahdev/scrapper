from __future__ import annotations

import gc
import logging
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from app.config import settings
from app.features.comment_enrichment.comment_filter import PROCESSABLE_COMMENT_CLASSES, classify_comment
from app.features.comment_enrichment.embedding import encode_comment_embeddings
from app.features.comment_enrichment.emotion import build_emotion_provider
from app.features.comment_enrichment.schemas import (
    ALL_COMMENT_ENRICHMENT_STEPS,
    CommentEnrichmentItem,
    CommentEnrichmentJobStatus,
    CommentEnrichmentRunMode,
    CommentEnrichmentRunRequest,
    CommentEnrichmentRunResult,
    CommentEnrichmentStatisticsResponse,
    CommentEnrichmentStatusResponse,
    CommentEnrichmentStep,
    CommentEnrichmentStepResult,
    CommentEnrichmentSummary,
)
from app.features.comment_enrichment.sentiment import build_sentiment_provider
from app.features.shared.platforms import PlatformName
from app.repositories.comment_enrichment_repository import (
    claim_comment_enrichment_candidates,
    count_comment_enrichment_candidates,
    get_comment_enrichment_summary,
    latest_comment_enrichment_job,
    list_recent_comment_enrichments,
    mark_comment_enrichment_job_failed,
    mark_comment_enrichment_job_started,
    mark_comment_enrichment_job_succeeded,
    mark_comment_step_failed,
    mark_comment_steps_skipped,
    save_comment_embedding_results,
    save_comment_emotion_results,
    save_comment_sentiment_results,
    update_comment_enrichment_job_progress,
)
from app.services.pipeline.helpers import format_duration

logger = logging.getLogger(__name__)


class CommentEnrichmentError(Exception):
    pass


def default_comment_enrichment_steps() -> list[CommentEnrichmentStep]:
    steps: list[CommentEnrichmentStep] = []
    if settings.comment_enrich_sentiment_enabled:
        steps.append("sentiment")
    if settings.comment_enrich_emotion_enabled:
        steps.append("emotion")
    if settings.comment_enrich_embedding_enabled:
        steps.append("embedding")
    return steps


def default_comment_enrichment_request(platform: PlatformName = "instagram") -> CommentEnrichmentRunRequest:
    return CommentEnrichmentRunRequest(
        platform=platform,
        max_items=settings.comment_enrich_max_items_per_cycle,
        steps=default_comment_enrichment_steps() or list(ALL_COMMENT_ENRICHMENT_STEPS),
        force_reprocess=False,
    )


def get_comment_enrichment_status(platform: PlatformName = "instagram") -> CommentEnrichmentStatusResponse:
    return CommentEnrichmentStatusResponse(
        platform=platform,
        summary=_summary(platform),
        current_job=_current_job(platform),
        recent_items=_recent_items(platform),
    )


def get_comment_enrichment_statistics(platform: PlatformName = "instagram") -> CommentEnrichmentStatisticsResponse:
    return CommentEnrichmentStatisticsResponse(
        platform=platform,
        summary=_summary(platform),
    )


def run_comment_enrichment(
    payload: CommentEnrichmentRunRequest,
    *,
    run_mode: CommentEnrichmentRunMode,
    job_id: UUID | None = None,
    retry_failed: bool = False,
) -> CommentEnrichmentRunResult:
    steps = _normalize_steps(payload.steps)
    if not steps:
        raise CommentEnrichmentError("Semua step comment enrichment sedang disabled.")

    logger.warning(
        "Job 6 comment enrichment started: platform=%s run_mode=%s max_items=%s steps=%s force_reprocess=%s retry_failed=%s",
        payload.platform,
        run_mode,
        payload.max_items,
        steps,
        payload.force_reprocess,
        retry_failed,
    )
    if job_id is not None:
        mark_comment_enrichment_job_started(job_id)

    candidates = claim_comment_enrichment_candidates(
        platform=payload.platform,
        steps=steps,
        limit=payload.max_items,
        force_reprocess=payload.force_reprocess,
        retry_failed=retry_failed,
    )
    skipped_count = _skip_non_processable_candidates(candidates)
    if skipped_count:
        candidates = [
            item
            for item in candidates
            if classify_comment(str(item.get("comment_text") or "")) in PROCESSABLE_COMMENT_CLASSES
        ]
    selected = len(candidates)
    logger.warning("[Job6] selected=%s skipped_non_processable=%s", selected, skipped_count)
    if job_id is not None:
        update_comment_enrichment_job_progress(
            job_id=job_id,
            current_step=steps[0] if selected else "completed",
            selected=selected,
            processed=0,
            failed=0,
        )

    remaining_steps_by_comment_id = {
        int(item["id"]): set(item["plan_steps"])
        for item in candidates
    }
    completed_comment_ids: set[int] = set()
    failed_comment_ids: set[int] = set()
    step_results: list[CommentEnrichmentStepResult] = []

    for step in steps:
        step_candidates = [item for item in candidates if step in item["plan_steps"]]
        if not step_candidates:
            continue
        started_at = datetime.now(UTC)
        if job_id is not None:
            update_comment_enrichment_job_progress(
                job_id=job_id,
                current_step=step,
                selected=selected,
                processed=len(completed_comment_ids),
                failed=len(failed_comment_ids),
            )
        processed, failed, model_name = _run_step(
            step,
            step_candidates,
            job_id=job_id,
            selected=selected,
            remaining_steps_by_comment_id=remaining_steps_by_comment_id,
            completed_comment_ids=completed_comment_ids,
            failed_comment_ids=failed_comment_ids,
        )
        finished_at = datetime.now(UTC)
        step_results.append(
            CommentEnrichmentStepResult(
                step=step,
                selected=len(step_candidates),
                processed=processed,
                failed=failed,
                model=model_name,
                duration=format_duration(started_at, finished_at),
            )
        )
        gc.collect()

    pending = count_comment_enrichment_candidates(
        platform=payload.platform,
        steps=steps,
        force_reprocess=False,
        retry_failed=False,
    )
    result = CommentEnrichmentRunResult(
        platform=payload.platform,
        run_mode=run_mode,
        selected=selected,
        processed=len(completed_comment_ids),
        failed=len(failed_comment_ids),
        pending=pending,
        progress_percentage=100.0 if selected == 0 else round((len(completed_comment_ids) / selected) * 100, 2),
        current_step="completed",
        steps=steps,
        force_reprocess=payload.force_reprocess,
        retry_failed=retry_failed,
        step_results=step_results,
        summary=_summary(payload.platform),
        recent_items=_recent_items(payload.platform),
    )
    if job_id is not None:
        update_comment_enrichment_job_progress(
            job_id=job_id,
            current_step="completed",
            selected=selected,
            processed=len(completed_comment_ids),
            failed=len(failed_comment_ids),
        )
        mark_comment_enrichment_job_succeeded(job_id=job_id, result=result.model_dump(mode="json"))

    logger.warning(
        "Job 6 comment enrichment finished: platform=%s run_mode=%s selected=%s processed=%s failed=%s pending=%s",
        payload.platform,
        run_mode,
        selected,
        len(completed_comment_ids),
        len(failed_comment_ids),
        pending,
    )
    return result


def fail_comment_enrichment_job(*, job_id: UUID, error_message: str) -> None:
    mark_comment_enrichment_job_failed(job_id=job_id, error_message=error_message)


def _normalize_steps(steps: list[CommentEnrichmentStep]) -> list[CommentEnrichmentStep]:
    requested = list(dict.fromkeys(steps))
    enabled = set(default_comment_enrichment_steps())
    return [step for step in requested if step in enabled]


def _run_step(
    step: CommentEnrichmentStep,
    candidates: list[dict[str, Any]],
    *,
    job_id: UUID | None,
    selected: int,
    remaining_steps_by_comment_id: dict[int, set[str]],
    completed_comment_ids: set[int],
    failed_comment_ids: set[int],
) -> tuple[int, int, str | None]:
    if step == "sentiment":
        return _run_sentiment_step(
            candidates,
            job_id=job_id,
            selected=selected,
            remaining_steps_by_comment_id=remaining_steps_by_comment_id,
            completed_comment_ids=completed_comment_ids,
            failed_comment_ids=failed_comment_ids,
        )
    if step == "emotion":
        return _run_emotion_step(
            candidates,
            job_id=job_id,
            selected=selected,
            remaining_steps_by_comment_id=remaining_steps_by_comment_id,
            completed_comment_ids=completed_comment_ids,
            failed_comment_ids=failed_comment_ids,
        )
    return _run_embedding_step(
        candidates,
        job_id=job_id,
        selected=selected,
        remaining_steps_by_comment_id=remaining_steps_by_comment_id,
        completed_comment_ids=completed_comment_ids,
        failed_comment_ids=failed_comment_ids,
    )


def _skip_non_processable_candidates(candidates: list[dict[str, Any]]) -> int:
    skipped_by_reason_and_steps: dict[tuple[str, tuple[CommentEnrichmentStep, ...]], list[int]] = {}
    for item in candidates:
        comment_class = classify_comment(str(item.get("comment_text") or ""))
        if comment_class in PROCESSABLE_COMMENT_CLASSES:
            continue
        plan_steps = tuple(item["plan_steps"])
        key = (comment_class, plan_steps)
        skipped_by_reason_and_steps.setdefault(key, []).append(int(item["id"]))

    for (comment_class, plan_steps), comment_ids in skipped_by_reason_and_steps.items():
        mark_comment_steps_skipped(
            comment_ids=comment_ids,
            steps=list(plan_steps),
            reason=f"Skipped comment enrichment: {comment_class}",
        )
        logger.warning(
            "[Job6] skipped non-processable comments: class=%s count=%s steps=%s",
            comment_class,
            len(comment_ids),
            list(plan_steps),
        )
    return sum(len(comment_ids) for comment_ids in skipped_by_reason_and_steps.values())


def _run_sentiment_step(
    candidates: list[dict[str, Any]],
    *,
    job_id: UUID | None,
    selected: int,
    remaining_steps_by_comment_id: dict[int, set[str]],
    completed_comment_ids: set[int],
    failed_comment_ids: set[int],
) -> tuple[int, int, str | None]:
    try:
        provider = build_sentiment_provider()
    except Exception as exc:
        comment_ids = [int(item["id"]) for item in candidates]
        failed_comment_ids.update(comment_ids)
        mark_comment_step_failed(comment_ids=comment_ids, step="sentiment", error_message=str(exc))
        _mark_step_attempted(
            comment_ids,
            "sentiment",
            remaining_steps_by_comment_id=remaining_steps_by_comment_id,
            completed_comment_ids=completed_comment_ids,
        )
        _update_progress_if_needed(
            job_id=job_id,
            current_step="sentiment",
            selected=selected,
            completed_comment_ids=completed_comment_ids,
            failed_comment_ids=failed_comment_ids,
        )
        logger.exception("[Job6][sentiment] provider failed to load.")
        return 0, len(comment_ids), settings.comment_sentiment_model
    processed = 0
    failed = 0
    model_name = getattr(provider, "model_name", settings.comment_sentiment_model)
    try:
        for batch_number, batch in enumerate(_batches(candidates, settings.comment_sentiment_batch_size), start=1):
            logger.warning("[Job6][sentiment] batch=%s size=%s", batch_number, len(batch))
            comment_ids = [int(item["id"]) for item in batch]
            try:
                predictions = provider.predict([str(item["comment_text"]) for item in batch])
                save_comment_sentiment_results(
                    results=[
                        {
                            "comment_id": int(item["id"]),
                            "sentiment": prediction.sentiment,
                            "sentiment_score": prediction.sentiment_score,
                            "sentiment_model": prediction.sentiment_model,
                        }
                        for item, prediction in zip(batch, predictions, strict=True)
                    ]
                )
                processed += len(comment_ids)
                _mark_step_attempted(
                    comment_ids,
                    "sentiment",
                    remaining_steps_by_comment_id=remaining_steps_by_comment_id,
                    completed_comment_ids=completed_comment_ids,
                )
            except Exception as exc:
                failed += len(comment_ids)
                failed_comment_ids.update(comment_ids)
                mark_comment_step_failed(comment_ids=comment_ids, step="sentiment", error_message=str(exc))
                _mark_step_attempted(
                    comment_ids,
                    "sentiment",
                    remaining_steps_by_comment_id=remaining_steps_by_comment_id,
                    completed_comment_ids=completed_comment_ids,
                )
                logger.exception("Comment sentiment batch failed: comment_ids=%s", comment_ids)
            _update_progress_if_needed(
                job_id=job_id,
                current_step="sentiment",
                selected=selected,
                completed_comment_ids=completed_comment_ids,
                failed_comment_ids=failed_comment_ids,
            )
    finally:
        logger.warning("[Job6][sentiment] success=%s failed=%s", processed, failed)
        logger.warning("[Job6][sentiment] releasing")
        try:
            provider.close()
        except Exception:
            logger.exception("[Job6][sentiment] provider release failed.")
        del provider
    return processed, failed, model_name


def _run_emotion_step(
    candidates: list[dict[str, Any]],
    *,
    job_id: UUID | None,
    selected: int,
    remaining_steps_by_comment_id: dict[int, set[str]],
    completed_comment_ids: set[int],
    failed_comment_ids: set[int],
) -> tuple[int, int, str | None]:
    try:
        provider = build_emotion_provider()
    except Exception as exc:
        comment_ids = [int(item["id"]) for item in candidates]
        failed_comment_ids.update(comment_ids)
        mark_comment_step_failed(comment_ids=comment_ids, step="emotion", error_message=str(exc))
        _mark_step_attempted(
            comment_ids,
            "emotion",
            remaining_steps_by_comment_id=remaining_steps_by_comment_id,
            completed_comment_ids=completed_comment_ids,
        )
        _update_progress_if_needed(
            job_id=job_id,
            current_step="emotion",
            selected=selected,
            completed_comment_ids=completed_comment_ids,
            failed_comment_ids=failed_comment_ids,
        )
        logger.exception("[Job6][emotion] provider failed to load.")
        return 0, len(comment_ids), settings.comment_emotion_model
    processed = 0
    failed = 0
    model_name = getattr(provider, "model_name", settings.comment_emotion_model)
    try:
        for batch_number, batch in enumerate(_batches(candidates, settings.comment_emotion_batch_size), start=1):
            logger.warning("[Job6][emotion] batch=%s size=%s", batch_number, len(batch))
            comment_ids = [int(item["id"]) for item in batch]
            try:
                predictions = provider.predict([str(item["comment_text"]) for item in batch])
                save_comment_emotion_results(
                    results=[
                        {
                            "comment_id": int(item["id"]),
                            "emotion": prediction.emotion,
                            "emotion_score": prediction.emotion_score,
                            "emotion_model": prediction.emotion_model,
                        }
                        for item, prediction in zip(batch, predictions, strict=True)
                    ]
                )
                processed += len(comment_ids)
                _mark_step_attempted(
                    comment_ids,
                    "emotion",
                    remaining_steps_by_comment_id=remaining_steps_by_comment_id,
                    completed_comment_ids=completed_comment_ids,
                )
            except Exception as exc:
                failed += len(comment_ids)
                failed_comment_ids.update(comment_ids)
                mark_comment_step_failed(comment_ids=comment_ids, step="emotion", error_message=str(exc))
                _mark_step_attempted(
                    comment_ids,
                    "emotion",
                    remaining_steps_by_comment_id=remaining_steps_by_comment_id,
                    completed_comment_ids=completed_comment_ids,
                )
                logger.exception("Comment emotion batch failed: comment_ids=%s", comment_ids)
            _update_progress_if_needed(
                job_id=job_id,
                current_step="emotion",
                selected=selected,
                completed_comment_ids=completed_comment_ids,
                failed_comment_ids=failed_comment_ids,
            )
    finally:
        logger.warning("[Job6][emotion] success=%s failed=%s", processed, failed)
        logger.warning("[Job6][emotion] releasing")
        try:
            provider.close()
        except Exception:
            logger.exception("[Job6][emotion] provider release failed.")
        del provider
    return processed, failed, model_name


def _run_embedding_step(
    candidates: list[dict[str, Any]],
    *,
    job_id: UUID | None,
    selected: int,
    remaining_steps_by_comment_id: dict[int, set[str]],
    completed_comment_ids: set[int],
    failed_comment_ids: set[int],
) -> tuple[int, int, str | None]:
    processed = 0
    failed = 0
    logger.warning("[Job6][embedding] provider=e5 model=%s", settings.comment_embedding_model)
    for batch_number, batch in enumerate(_batches(candidates, settings.comment_embedding_batch_size), start=1):
        logger.warning("[Job6][embedding] batch=%s size=%s", batch_number, len(batch))
        comment_ids = [int(item["id"]) for item in batch]
        try:
            vectors = encode_comment_embeddings([str(item["comment_text"]) for item in batch])
            save_comment_embedding_results(
                results=[
                    {
                        "comment_id": int(item["id"]),
                        "embedding": vector,
                        "embedding_model": settings.comment_embedding_model,
                    }
                    for item, vector in zip(batch, vectors, strict=True)
                ]
            )
            processed += len(comment_ids)
            _mark_step_attempted(
                comment_ids,
                "embedding",
                remaining_steps_by_comment_id=remaining_steps_by_comment_id,
                completed_comment_ids=completed_comment_ids,
            )
        except Exception as exc:
            failed += len(comment_ids)
            failed_comment_ids.update(comment_ids)
            mark_comment_step_failed(comment_ids=comment_ids, step="embedding", error_message=str(exc))
            _mark_step_attempted(
                comment_ids,
                "embedding",
                remaining_steps_by_comment_id=remaining_steps_by_comment_id,
                completed_comment_ids=completed_comment_ids,
            )
            logger.exception("Comment embedding batch failed: comment_ids=%s", comment_ids)
        _update_progress_if_needed(
            job_id=job_id,
            current_step="embedding",
            selected=selected,
            completed_comment_ids=completed_comment_ids,
            failed_comment_ids=failed_comment_ids,
        )
    return processed, failed, settings.comment_embedding_model


def _mark_step_attempted(
    comment_ids: list[int],
    step: str,
    *,
    remaining_steps_by_comment_id: dict[int, set[str]],
    completed_comment_ids: set[int],
) -> None:
    for comment_id in comment_ids:
        remaining = remaining_steps_by_comment_id.get(comment_id)
        if remaining is None:
            continue
        remaining.discard(step)
        if not remaining:
            completed_comment_ids.add(comment_id)


def _update_progress_if_needed(
    *,
    job_id: UUID | None,
    current_step: str,
    selected: int,
    completed_comment_ids: set[int],
    failed_comment_ids: set[int],
) -> None:
    if job_id is None:
        return
    update_comment_enrichment_job_progress(
        job_id=job_id,
        current_step=current_step,
        selected=selected,
        processed=len(completed_comment_ids),
        failed=len(failed_comment_ids),
    )


def _batches(items: list[dict[str, Any]], batch_size: int) -> list[list[dict[str, Any]]]:
    return [
        items[index : index + batch_size]
        for index in range(0, len(items), max(1, batch_size))
    ]


def _summary(platform: PlatformName) -> CommentEnrichmentSummary:
    return CommentEnrichmentSummary(**get_comment_enrichment_summary(platform=platform))


def _current_job(platform: PlatformName) -> CommentEnrichmentJobStatus | None:
    row = latest_comment_enrichment_job(platform)
    return CommentEnrichmentJobStatus(**row) if row else None


def _recent_items(platform: PlatformName) -> list[CommentEnrichmentItem]:
    return [
        CommentEnrichmentItem(**item)
        for item in list_recent_comment_enrichments(platform=platform, limit=20)
    ]
