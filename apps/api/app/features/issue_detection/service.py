from __future__ import annotations

import json
import logging
import math
import re
import time
import warnings
from dataclasses import dataclass, replace
from datetime import UTC, date, datetime, timedelta
from hashlib import sha1
from pathlib import Path
from typing import Any

from redis import Redis

from app.clients.llm import (
    ChatMessage,
    LlmClient,
    LlmClientError,
    LlmProviderConfig,
    LlmTimeoutError,
    build_llm_provider_config,
)
from app.config import settings
from app.features.issue_detection.schemas import (
    IssueClusterGenerateRequest,
    IssueDetectionRunRequest,
    IssueDetectionRunResponse,
)
from app.repositories.issue_detection_repository import (
    add_issue_detection_job_tokens,
    apply_issue_assignment_results,
    assign_content_to_issue,
    claim_embedding_candidates,
    count_social_issues as count_social_issue_rows,
    create_cluster_preview_run,
    create_issue,
    find_reusable_cluster_preview_run,
    get_cluster_preview_run,
    get_latest_cluster_preview_run,
    get_social_issue_detail,
    has_do_not_merge_history,
    get_issue_detection_candidate_diagnostics,
    list_active_issues,
    list_issue_metric_source_rows,
    list_social_issues as list_social_issue_rows,
    list_assignment_candidates,
    list_cluster_candidates,
    list_cluster_member_fingerprint_statuses,
    list_cluster_preview_snapshots,
    list_issue_merge_backfill_candidates,
    list_issues_by_ids,
    list_merge_candidate_issues,
    list_pending_clusters,
    list_recent_closed_issues,
    merge_issues,
    clear_pending_cluster_members,
    mark_cluster_low_confidence,
    mark_cluster_failed,
    mark_cluster_members,
    record_cluster_assignment_decision,
    mark_embedding_failed,
    record_issue_merge_decision,
    refresh_issue_metadata,
    reopen_closed_issue,
    save_content_embeddings,
    SocialIssueNotFoundError,
    social_issue_total_pages,
    update_cluster_preview_snapshot_status,
    update_cluster_preview_run_status,
    update_issue_lifecycle_statuses,
    upsert_issue_metrics,
)
from app.services.embedding import EmbeddingServiceError, encode_texts as encode_embedding_texts

PROMPT_PATH = Path(__file__).resolve().with_name("prompt.txt")
logger = logging.getLogger(__name__)
DEFAULT_CLUSTER_WINDOW_DAYS = 7
DEFAULT_BACKFILL_CLUSTER_WINDOW_DAYS = 30
ISSUE_METADATA_REPAIR_SYSTEM_PROMPT = (
    "Perbaiki output menjadi satu JSON object valid, minified, tanpa markdown. "
    "Jangan menambah narasi. reason maksimal 150 karakter. "
    "canonical_event_summary maksimal 300 karakter."
)
ISSUE_METADATA_RETRY_SAME_REQUEST_PROMPT = (
    "Balas ulang satu JSON object valid, minified, tanpa markdown, tanpa teks lain."
)
VALID_ISSUE_SCOPES = {"SPECIFIC_EVENT", "ONGOING_CASE", "EVENT_SERIES", "GENERAL_ISSUE", "GENERAL", "SPECIFIC"}
_KNOWN_LLM_ATTEMPT_ERROR_KINDS = {
    "reasoning_budget_exhausted",
    "reasoning_budget_exhausted_after_recovery",
    "provider_empty_response",
    "provider_length_response",
    "provider_request_failed",
    "provider_timeout",
    "provider_transient_error",
    "truncated_json",
    "invalid_json",
    "schema_invalid",
}
_AUTO_ACTION_CONFLICTS = {
    "main_entity_mismatch",
    "event_tokens_mismatch",
    "location_mismatch",
    "event_date_far",
    "specific_event_temporal_mismatch",
    "identifying_detail_mismatch",
}
_HARD_CASE_CONFLICT_COMBINATIONS = (
    {"identifying_detail_mismatch"},
    {"main_entity_mismatch", "location_mismatch"},
    {"main_entity_mismatch", "event_tokens_mismatch"},
    {"main_entity_mismatch", "identifying_detail_mismatch"},
    {"location_mismatch", "identifying_detail_mismatch"},
    {"location_mismatch", "event_tokens_mismatch", "event_date_far"},
)
_STRUCTURED_CASE_ANCHORS = {"entity", "location", "event_date"}
_CONTEXT_CASE_ANCHORS = {"event_context", "event_type"}
_PARENT_EVENT_UPDATE_CONFLICTS = {
    "main_entity_mismatch",
    "event_tokens_mismatch",
    "subtopic_mismatch_penalty",
}
_CASE_UPDATE_SCOPES = {"ONGOING_CASE", "EVENT_SERIES"}
_SPECIFIC_EVENT_SCOPE = "SPECIFIC_EVENT"
_CASE_ANCHOR_CONFLICTS = {
    "entity": {"main_entity_mismatch"},
    "location": {"location_mismatch"},
    "event_date": {"event_date_far", "specific_event_temporal_mismatch"},
    "event_context": {"event_tokens_mismatch"},
    "event_type": {"event_tokens_mismatch"},
    "identifying_detail": {"identifying_detail_mismatch"},
}
_MERGE_CONFLICT_PENALTIES = {
    "main_entity_mismatch": 0.20,
    "location_mismatch": 0.20,
    "event_tokens_mismatch": 0.22,
    "event_date_far": 0.18,
    "specific_event_temporal_mismatch": 0.24,
    "identifying_detail_mismatch": 0.22,
    "subtopic_mismatch_penalty": 0.02,
}


def list_issue_summaries(
    *,
    platform: str,
    assignment_version: str,
    limit: int,
    page: int = 1,
    page_size: int | None = None,
    sort: str = "recommended",
    include_history: bool = False,
    include_debug_scores: bool = False,
    status: str | None = None,
    rapid_growth: bool | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    primary_topic: str | None = None,
    search: str | None = None,
) -> list[dict[str, Any]]:
    safe_page = max(1, page)
    safe_limit = max(1, min(page_size if page_size is not None else limit, 500))
    offset = (safe_page - 1) * safe_limit if page_size is not None or safe_page > 1 else 0
    rows = list_social_issue_rows(
        platform=platform,
        assignment_version=assignment_version,
        limit=safe_limit,
        offset=offset,
        include_history=include_history,
        sort=sort,
        status=status,
        rapid_growth=rapid_growth,
        date_from=date_from,
        date_to=date_to,
        primary_topic=primary_topic,
        search=search,
    )
    if include_debug_scores:
        return rows
    for item in rows:
        item.pop("growth_score", None)
        item.pop("volume_score", None)
        item.pop("engagement_score", None)
        item.pop("recency_score", None)
        item.pop("current_window_engagement", None)
    return rows


def count_issue_summaries(
    *,
    platform: str,
    assignment_version: str,
    page_size: int,
    include_history: bool = False,
    status: str | None = None,
    rapid_growth: bool | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    primary_topic: str | None = None,
    search: str | None = None,
) -> dict[str, int]:
    total_items = count_social_issue_rows(
        platform=platform,
        assignment_version=assignment_version,
        include_history=include_history,
        status=status,
        rapid_growth=rapid_growth,
        date_from=date_from,
        date_to=date_to,
        primary_topic=primary_topic,
        search=search,
    )
    return {
        "total_items": total_items,
        "total_pages": social_issue_total_pages(total_items, page_size),
    }


def select_recent_issue_summaries(items: list[dict[str, Any]], *, limit: int) -> list[dict[str, Any]]:
    safe_limit = max(1, min(limit, 500))
    return sorted(
        items,
        key=lambda item: item.get("last_seen_at") or datetime.min.replace(tzinfo=UTC),
        reverse=True,
    )[:safe_limit]


def select_top_issue_summaries(items: list[dict[str, Any]], *, limit: int) -> list[dict[str, Any]]:
    safe_limit = max(1, min(limit, 500))
    return sorted(
        items,
        key=lambda item: (
            float(item.get("priority_score") or 0),
            int(item.get("current_window_count") or 0),
            int(item.get("content_count") or 0),
        ),
        reverse=True,
    )[:safe_limit]


def _score_issue_summary(row: dict[str, Any], *, metrics: dict[str, Any], now: datetime) -> dict[str, Any]:
    current_count = int(metrics.get("current_window_count") or 0)
    previous_count = int(metrics.get("previous_window_count") or 0)
    absolute_growth = current_count - previous_count
    growth_rate = absolute_growth / max(previous_count, settings.issue_growth_baseline_floor)
    growth_level = _classify_issue_growth(
        current_count=current_count,
        absolute_growth=absolute_growth,
        growth_rate=growth_rate,
    )
    engagement_value = int(metrics.get("current_window_engagement") or metrics.get("total_engagement") or 0)
    growth_score = _growth_component_score(
        current_count=current_count,
        absolute_growth=absolute_growth,
        growth_rate=growth_rate,
    )
    volume_score = _log_score(current_count or int(row.get("content_count") or 0), settings.issue_priority_volume_soft_cap)
    engagement_score = _log_score(engagement_value, settings.issue_priority_engagement_soft_cap)
    recency_score = _recency_score(metrics.get("latest_observed_at") or row.get("last_seen_at"), now=now)
    priority_score = round(
        (
            (0.40 * growth_score)
            + (0.30 * volume_score)
            + (0.20 * engagement_score)
            + (0.10 * recency_score)
        )
        * 100,
        1,
    )
    return {
        **row,
        "growth_level": growth_level,
        "growth_rate": round(growth_rate, 4),
        "absolute_growth": absolute_growth,
        "current_window_count": current_count,
        "previous_window_count": previous_count,
        "priority_score": priority_score,
        "growth_score": round(growth_score, 4),
        "volume_score": round(volume_score, 4),
        "engagement_score": round(engagement_score, 4),
        "recency_score": round(recency_score, 4),
        "current_window_engagement": int(metrics.get("current_window_engagement") or 0),
        "total_engagement": int(metrics.get("total_engagement") or 0),
        "metrics_calculated_at": metrics.get("metrics_calculated_at") or now,
    }


def _classify_issue_growth(*, current_count: int, absolute_growth: int, growth_rate: float) -> str:
    if (
        current_count >= settings.issue_rapid_min_current_count
        and absolute_growth >= settings.issue_rapid_min_absolute_growth
        and growth_rate >= settings.issue_rapid_min_growth_rate
    ):
        return "RAPID"
    if (
        current_count >= settings.issue_rising_min_current_count
        and growth_rate >= settings.issue_rising_min_growth_rate
    ):
        return "RISING"
    if growth_rate < settings.issue_declining_max_growth_rate:
        return "DECLINING"
    return "STABLE"


def _growth_component_score(*, current_count: int, absolute_growth: int, growth_rate: float) -> float:
    rate_score = _bounded_ratio(max(growth_rate, 0.0), max(settings.issue_rapid_min_growth_rate, 0.01))
    absolute_score = _bounded_ratio(
        max(float(absolute_growth), 0.0),
        max(float(settings.issue_rapid_min_absolute_growth), 1.0),
    )
    current_score = _bounded_ratio(
        float(current_count),
        max(float(settings.issue_rapid_min_current_count), 1.0),
    )
    return (0.50 * rate_score) + (0.30 * absolute_score) + (0.20 * current_score)


def _bounded_ratio(value: float, soft_cap: float) -> float:
    if value <= 0:
        return 0.0
    if soft_cap <= 0:
        return 1.0
    return min(value / soft_cap, 1.0)


def _log_score(value: int | float, soft_cap: int | float) -> float:
    bounded_value = max(float(value), 0.0)
    bounded_cap = max(float(soft_cap), 1.0)
    return min(math.log1p(bounded_value) / math.log1p(bounded_cap), 1.0)


def _recency_score(value: Any, *, now: datetime) -> float:
    observed_at = _coerce_datetime_utc(value)
    if observed_at is None:
        return 0.0
    age_hours = max((now - observed_at).total_seconds() / 3600, 0.0)
    half_life = max(float(settings.issue_priority_recency_half_life_hours), 0.1)
    return 0.5 ** (age_hours / half_life)


_issue_metrics_redis_client: Redis | None = None


def _issue_metrics_redis() -> Redis:
    global _issue_metrics_redis_client
    if _issue_metrics_redis_client is None:
        _issue_metrics_redis_client = Redis.from_url(settings.redis_url, decode_responses=True)
    return _issue_metrics_redis_client


def _issue_metrics_lock_key(platform: str) -> str:
    return f"{settings.redis_key_prefix}issue-metrics-refresh:{platform}"


def refresh_issue_metrics(payload: IssueDetectionRunRequest | None = None) -> IssueDetectionRunResponse:
    request = payload or IssueDetectionRunRequest()
    started_at = datetime.now(UTC)
    lock = _issue_metrics_redis().lock(
        _issue_metrics_lock_key(request.platform),
        timeout=max(300, settings.issue_growth_window_hours * 3600),
        blocking_timeout=0,
    )
    if not lock.acquire(blocking=False):
        logger.warning("Issue metrics refresh skipped because another refresh is running: platform=%s", request.platform)
        return IssueDetectionRunResponse(step="issue_metrics_refresh", skipped=1)
    try:
        rows = list_issue_metric_source_rows(
            platform=request.platform,
            assignment_version=settings.issue_detection_assignment_version,
            window_hours=settings.issue_growth_window_hours,
            now=started_at,
        )
        metrics = []
        for row in rows:
            scored = _score_issue_summary(row, metrics=row, now=started_at)
            metrics.append(
                {
                    "issue_id": int(scored["id"]),
                    "current_window_count": int(scored["current_window_count"]),
                    "previous_window_count": int(scored["previous_window_count"]),
                    "absolute_growth": int(scored["absolute_growth"]),
                    "growth_rate": float(scored["growth_rate"]),
                    "growth_level": str(scored["growth_level"]),
                    "growth_score": float(scored["growth_score"]),
                    "volume_score": float(scored["volume_score"]),
                    "engagement_score": float(scored["engagement_score"]),
                    "recency_score": float(scored["recency_score"]),
                    "current_window_engagement": int(scored["current_window_engagement"]),
                    "priority_score": float(scored["priority_score"]),
                    "calculated_at": started_at,
                }
            )
        upsert_issue_metrics(platform=request.platform, metrics=metrics)
        logger.warning(
            "Issue metrics refresh finished: platform=%s issues_scored=%s duration_seconds=%s",
            request.platform,
            len(metrics),
            int((datetime.now(UTC) - started_at).total_seconds()),
        )
        return IssueDetectionRunResponse(
            step="issue_metrics_refresh",
            processed_issues=len(metrics),
            issues_updated=len(metrics),
            metrics_calculated_at=started_at,
        )
    finally:
        try:
            lock.release()
        except Exception:
            logger.exception("Issue metrics refresh lock release failed: platform=%s", request.platform)


_REOPEN_HARD_CONFLICTS = {
    "main_entity_mismatch",
    "location_mismatch",
    "event_tokens_mismatch",
    "event_date_far",
    "identifying_detail_mismatch",
}
_REOPEN_STRONG_CASE_ANCHORS = _STRUCTURED_CASE_ANCHORS | _CONTEXT_CASE_ANCHORS | {"identifying_detail"}
_REOPEN_THRESHOLD_MARGIN = 0.05
_ISSUE_REUSE_ALLOWED_DECISIONS = {"SAME_ISSUE", "SAME_CASE_UPDATE"}


def _build_issue_detection_llm_config() -> LlmProviderConfig:
    config = build_llm_provider_config(settings)
    issue_model = settings.issue_detection_llm_model.strip()
    if not issue_model:
        return config
    return replace(config, model=issue_model)


def _issue_detection_provider_options() -> dict[str, Any] | None:
    if settings.issue_detection_reasoning_enabled:
        return None
    if settings.issue_detection_reasoning_disable_mode == "none":
        return None
    return {"extra_body": {"enable_thinking": False}}


def _issue_detection_llm_normal_max_tokens() -> int:
    return max(1, int(settings.issue_detection_llm_max_output_tokens))


def _issue_detection_llm_recovery_max_tokens() -> int:
    normal_max_tokens = _issue_detection_llm_normal_max_tokens()
    recovery_max_tokens = max(1, int(settings.issue_detection_llm_recovery_max_output_tokens))
    return max(normal_max_tokens + 1, recovery_max_tokens)


class IssueDetectionError(Exception):
    pass


@dataclass(frozen=True)
class IssueCluster:
    cluster_id: str
    primary_topic: str
    subtopic: str | None
    members: list[dict[str, Any]]
    centroid: list[float]
    cohesion: float
    mean_pairwise_similarity: float = 0.0
    min_pairwise_similarity: float = 0.0
    p10_pairwise_similarity: float = 0.0
    cluster_diameter: float = 0.0
    detected_subcluster_count: int = 1
    representative_content_ids: list[int] | None = None
    window_start: datetime | None = None
    window_end: datetime | None = None
    subtopic_distribution: dict[str, int] | None = None
    subtopic_consistency_ratio: float = 1.0
    preview_status: str = "PREVIEW"
    source_type: str = "CLUSTER"


_BOILERPLATE_PATTERNS = [
    r"warning[:\-\s].*$",
    r"perhatian[:\-\s].*$",
    r"disclaimer[:\-\s].*$",
    r"konten ini hanya.*$",
    r"untuk informasi lebih lanjut.*$",
    r"follow akun.*$",
    r"jangan lupa (?:like|share|comment|subscribe).*$",
]


def generate_pending_embeddings(payload: IssueDetectionRunRequest) -> IssueDetectionRunResponse:
    logger.warning(
        "Issue detection embeddings started: platform=%s batch_size=%s force_reprocess=%s model=%s version=%s",
        payload.platform,
        payload.batch_size,
        payload.force_reprocess,
        settings.issue_detection_embedding_model,
        settings.issue_detection_embedding_version,
    )
    candidates = claim_embedding_candidates(
        platform=payload.platform,
        limit=min(payload.batch_size, settings.issue_detection_max_embeddings_per_run),
        embedding_model=settings.issue_detection_embedding_model,
        embedding_version=settings.issue_detection_embedding_version,
        assignment_version=settings.issue_detection_assignment_version,
        force_reprocess=payload.force_reprocess,
    )
    if not candidates:
        logger.warning("Issue detection embeddings no candidates: platform=%s", payload.platform)
        _log_candidate_diagnostics(payload.platform)
        return IssueDetectionRunResponse(step="generate_pending_embeddings")

    try:
        logger.warning(
            "Issue detection embeddings encoding: platform=%s candidate_count=%s content_ids=%s",
            payload.platform,
            len(candidates),
            [int(item["id"]) for item in candidates],
        )
        vectors = _encode_texts(
            [_build_embedding_input(_build_event_embedding_text(str(item["caption_clean"]))) for item in candidates]
        )
    except Exception:
        mark_embedding_failed(
            content_ids=[int(item["id"]) for item in candidates],
            embedding_model=settings.issue_detection_embedding_model,
            embedding_version=settings.issue_detection_embedding_version,
        )
        logger.exception("Issue detection embedding generation failed.")
        raise

    save_content_embeddings(
        embeddings=[
            {"id": int(item["id"]), "embedding": vector}
            for item, vector in zip(candidates, vectors, strict=True)
        ],
        embedding_model=settings.issue_detection_embedding_model,
        embedding_version=settings.issue_detection_embedding_version,
        assignment_version=settings.issue_detection_assignment_version,
        force_reprocess=payload.force_reprocess,
    )
    _write_faiss_index(
        name="contents",
        vectors=vectors,
        ids=[int(item["id"]) for item in candidates],
    )
    logger.warning(
        "Issue detection embeddings finished: platform=%s processed=%s faiss_path=%s",
        payload.platform,
        len(candidates),
        settings.issue_detection_faiss_path,
    )
    return IssueDetectionRunResponse(
        step="generate_pending_embeddings",
        processed=len(candidates),
        pending=len(candidates),
    )


def assign_existing_issues(payload: IssueDetectionRunRequest) -> IssueDetectionRunResponse:
    logger.warning(
        "Issue detection assignment started: platform=%s batch_size=%s force_reprocess=%s threshold=%s",
        payload.platform,
        payload.batch_size,
        payload.force_reprocess,
        settings.issue_detection_existing_issue_threshold,
    )
    candidates = list_assignment_candidates(
        platform=payload.platform,
        embedding_model=settings.issue_detection_embedding_model,
        embedding_version=settings.issue_detection_embedding_version,
        assignment_version=settings.issue_detection_assignment_version,
        limit=min(payload.batch_size, settings.issue_detection_max_assignments_per_run),
        window_days=settings.issue_detection_candidate_window_days,
        force_reprocess=payload.force_reprocess,
    )
    if not candidates:
        logger.warning("Issue detection assignment no candidates: platform=%s", payload.platform)
        _log_candidate_diagnostics(payload.platform)
        return IssueDetectionRunResponse(step="assign_existing_issues")

    assigned = 0
    issue_cache: dict[str, list[dict[str, Any]]] = {}
    for item in candidates:
        topic = str(item["primary_topic"])
        issues = issue_cache.setdefault(
            topic,
            list_active_issues(
                primary_topic=topic,
                window_days=settings.issue_detection_candidate_window_days,
            ),
        )
        candidate_facts = _extract_event_facts(
            caption=str(item.get("caption_clean") or ""),
            published_at=item.get("published_at"),
            main_event=item.get("main_event"),
            main_entity=item.get("main_entity"),
            location=item.get("location"),
            event_date=item.get("event_date"),
        )
        compatible_issues = [
            issue
            for issue in issues
            if _should_compare_despite_subtopic_mismatch(
                left_subtopic=item.get("subtopic"),
                right_subtopic=issue.get("subtopic"),
                left_facts=candidate_facts,
                right_facts=_issue_facts(issue),
                left_scope=None,
                right_scope=issue.get("issue_scope"),
            )
        ]
        match = _best_issue_match(item, compatible_issues, topic=topic)
        if match is None:
            continue
        match_similarity = float(match["similarity"])
        if not _is_existing_issue_match_assignable(match):
            logger.warning(
                "Issue detection assignment skipped incompatible existing issue: content_id=%s issue_id=%s similarity=%.4f relation_type=%s case_anchor_compatible=%s shared_case_anchors=%s conflict_reasons=%s",
                int(item["id"]),
                match["issue_id"],
                match_similarity,
                match.get("relation_type"),
                match.get("case_anchor_compatible"),
                match.get("shared_case_anchors"),
                match.get("event_consistency_reasons"),
            )
            continue
        event_consistency_status = str(match.get("event_consistency_status") or "UNKNOWN")
        event_consistency_reasons = list(match.get("event_consistency_reasons") or [])

        assign_content_to_issue(
            content_id=int(item["id"]),
            issue_id=int(match["issue_id"]),
            similarity=float(match["similarity"]),
            assignment_version=settings.issue_detection_assignment_version,
            update_centroid=(
                float(match["similarity"]) >= settings.issue_detection_centroid_update_threshold
                and event_consistency_status != "INCONSISTENT"
            ),
            content_embedding=item["embedding"],
            similarity_source="EXISTING_ISSUE_CENTROID",
            event_consistency_status=event_consistency_status,
            event_consistency_reasons=event_consistency_reasons,
            relation_type=str(match.get("relation_type") or "CORE_EVENT"),
            shared_case_anchors=list(match.get("shared_case_anchors") or []),
            assignment_reason=str(match.get("assignment_reason") or "existing_issue_match"),
        )
        assigned += 1

    logger.warning(
        "Issue detection assignment finished: platform=%s processed=%s assigned=%s pending=%s topics=%s",
        payload.platform,
        len(candidates),
        assigned,
        len(candidates) - assigned,
        sorted(issue_cache.keys()),
    )
    return IssueDetectionRunResponse(
        step="assign_existing_issues",
        processed=len(candidates),
        assigned=assigned,
        pending=len(candidates) - assigned,
    )


def cluster_pending_contents(payload: IssueDetectionRunRequest) -> IssueDetectionRunResponse:
    cluster_window_days = _cluster_window_days(payload)
    logger.warning(
        "Issue detection clustering started: platform=%s backfill_mode=%s backfill_days=%s cluster_window_days=%s min_contents=%s cohesion_threshold=%s",
        payload.platform,
        payload.backfill_mode,
        settings.issue_detection_backfill_days,
        cluster_window_days,
        settings.issue_detection_cluster_min_contents,
        settings.issue_detection_cluster_cohesion_threshold,
    )
    clusters = _cluster_pending(payload)
    _replace_pending_cluster_members(payload, clusters)
    logger.warning(
        "Issue detection clustering finished: platform=%s clusters=%s clustered_contents=%s",
        payload.platform,
        len(clusters),
        sum(len(cluster.members) for cluster in clusters),
    )
    return IssueDetectionRunResponse(
        step="cluster_pending_contents",
        processed=sum(len(cluster.members) for cluster in clusters),
        clusters=len(clusters),
    )


def generate_issues(
    payload: IssueDetectionRunRequest,
    *,
    llm_client: LlmClient | None = None,
    job_id: Any | None = None,
) -> IssueDetectionRunResponse:
    logger.warning(
        "Issue detection issue generation started: platform=%s max_clusters=%s prompt_version=%s",
        payload.platform,
        settings.issue_detection_max_clusters_per_run,
        settings.issue_detection_prompt_version,
    )
    stored_clusters = list_pending_clusters(
        platform=payload.platform,
        embedding_model=settings.issue_detection_embedding_model,
        embedding_version=settings.issue_detection_embedding_version,
        assignment_version=settings.issue_detection_assignment_version,
        limit=settings.issue_detection_max_clusters_per_run,
    )
    stored_cluster_candidates = [
        _cluster_from_stored(item)
        for item in stored_clusters
        if len(item["members"]) >= settings.issue_detection_cluster_min_contents
    ]
    clusters = _refine_candidate_clusters(stored_cluster_candidates)
    if _cluster_member_id_groups(clusters) != _cluster_member_id_groups(stored_cluster_candidates):
        logger.warning(
            "Issue detection stored pending clusters refined before generation: platform=%s stored_clusters=%s stored_members=%s refined_clusters=%s refined_members=%s",
            payload.platform,
            len(stored_cluster_candidates),
            sum(len(cluster.members) for cluster in stored_cluster_candidates),
            len(clusters),
            sum(len(cluster.members) for cluster in clusters),
        )
        _replace_pending_cluster_members(
            payload,
            clusters,
            content_ids=[
                int(member["id"])
                for cluster in stored_cluster_candidates
                for member in cluster.members
            ],
        )
    if not clusters:
        clusters = _cluster_pending(payload)
        _replace_pending_cluster_members(payload, clusters)

    if not payload.force_reprocess and len(clusters) < settings.issue_detection_max_clusters_per_run:
        clustered_content_ids = {
            int(member["id"])
            for cluster in clusters
            for member in cluster.members
        }
        clusters.extend(
            _micro_clusters_from_pending(
                payload,
                excluded_content_ids=clustered_content_ids,
                limit=settings.issue_detection_max_clusters_per_run - len(clusters),
            )
        )

    # Normal Job 5 uses create-first reconciliation; see docs/issue-detection/job5-issue-generation-reconciliation.md.
    preexisting_issue_ids = _capture_preexisting_issue_ids()
    if not clusters:
        logger.warning("Issue detection issue generation no clusters: platform=%s", payload.platform)
        preexisting_merged = detect_and_merge_existing_issues(
            llm_client=llm_client,
            eligible_issue_ids=preexisting_issue_ids,
        )
        return IssueDetectionRunResponse(step="generate_issues", issues_updated=preexisting_merged)

    new_issue_ids: list[int] = []
    result = _generate_issues_from_clusters(
        payload=payload,
        clusters=clusters,
        response_step="generate_issues",
        llm_client=llm_client,
        job_id=job_id,
        allow_existing_issue_reuse=False,
        created_issue_ids=new_issue_ids,
    )
    preexisting_merged = detect_and_merge_existing_issues(
        llm_client=llm_client,
        eligible_issue_ids=preexisting_issue_ids,
    )
    new_merged = _reconcile_new_issues_with_preexisting(
        new_issue_ids=new_issue_ids,
        preexisting_issue_ids=preexisting_issue_ids,
        llm_client=llm_client,
        job_id=job_id,
    )
    result.issues_updated = int(getattr(result, "issues_updated", 0)) + preexisting_merged + new_merged
    return result


def _replace_pending_cluster_members(
    payload: IssueDetectionRunRequest,
    clusters: list[IssueCluster],
    *,
    content_ids: list[int] | None = None,
) -> None:
    clear_pending_cluster_members(
        platform=payload.platform,
        embedding_model=settings.issue_detection_embedding_model,
        embedding_version=settings.issue_detection_embedding_version,
        assignment_version=settings.issue_detection_assignment_version,
        backfill_days=settings.issue_detection_backfill_days if payload.backfill_mode else _cluster_window_days(payload),
        content_ids=content_ids,
    )
    for cluster in clusters:
        mark_cluster_members(
            cluster_id=cluster.cluster_id,
            members=cluster.members,
            assignment_version=settings.issue_detection_assignment_version,
        )


def _cluster_member_id_groups(clusters: list[IssueCluster]) -> list[tuple[int, ...]]:
    return sorted(
        tuple(sorted(int(member["id"]) for member in cluster.members))
        for cluster in clusters
    )


def generate_cluster_preview_issues(
    payload: IssueClusterGenerateRequest,
    *,
    llm_client: LlmClient | None = None,
    job_id: Any | None = None,
) -> IssueDetectionRunResponse:
    run = (
        get_latest_cluster_preview_run(
            platform=payload.platform,
            embedding_model=settings.issue_detection_embedding_model,
            embedding_version=settings.issue_detection_embedding_version,
            assignment_version=settings.issue_detection_assignment_version,
        )
        if payload.cluster_run_id is None
        else get_cluster_preview_run(cluster_run_id=payload.cluster_run_id)
    )
    if run is None:
        raise IssueDetectionError("Cluster preview run belum tersedia.")
    generates_selected_clusters = bool(payload.cluster_ids)
    if str(run.get("status")) == "COMMITTED" and not payload.force_reprocess and not generates_selected_clusters:
        raise IssueDetectionError("Cluster preview run sudah di-commit. Gunakan force_reprocess=true untuk commit ulang.")
    cluster_run_id = run["id"]
    committable_statuses = ["PREVIEW"]
    if payload.force_reprocess:
        committable_statuses = ["PREVIEW", "GENERATED", "REJECTED", "FAILED"]
    snapshots = list_cluster_preview_snapshots(
        cluster_run_id=cluster_run_id,
        limit=settings.issue_detection_max_clusters_per_run,
        statuses=committable_statuses,
        cluster_ids=payload.cluster_ids,
    )
    if not snapshots:
        logger.warning(
            "Issue detection preview issue generation no committable clusters: platform=%s cluster_run_id=%s cluster_ids=%s statuses=%s",
            payload.platform,
            cluster_run_id,
            payload.cluster_ids,
            committable_statuses,
        )
        if str(run.get("status")) != "COMMITTED":
            remaining_preview_snapshots = list_cluster_preview_snapshots(
                cluster_run_id=cluster_run_id,
                limit=1,
                statuses=["PREVIEW"],
            )
            if not remaining_preview_snapshots:
                update_cluster_preview_run_status(cluster_run_id=cluster_run_id, status="COMMITTED")
        return IssueDetectionRunResponse(step="generate_cluster_preview_issues")
    clusters = [
        _cluster_from_stored(item)
        for item in snapshots
        if len(item["members"]) >= settings.issue_detection_cluster_min_contents
    ]
    result = _generate_issues_from_clusters(
        payload=payload,
        clusters=clusters,
        response_step="generate_cluster_preview_issues",
        llm_client=llm_client,
        job_id=job_id,
        cluster_run_id=cluster_run_id,
    )
    remaining_preview_snapshots = list_cluster_preview_snapshots(
        cluster_run_id=cluster_run_id,
        limit=1,
        statuses=["PREVIEW"],
    )
    run_committed = not remaining_preview_snapshots
    if run_committed:
        update_cluster_preview_run_status(cluster_run_id=cluster_run_id, status="COMMITTED")
    merged = detect_and_merge_existing_issues(llm_client=llm_client)
    result.issues_updated = int(getattr(result, "issues_updated", 0)) + merged
    logger.warning(
        "Issue detection preview issue generation finished: platform=%s cluster_run_id=%s force_reprocess=%s run_committed=%s clusters=%s assigned=%s created=%s merged=%s",
        payload.platform,
        cluster_run_id,
        payload.force_reprocess,
        run_committed,
        result.clusters,
        result.assigned,
        result.issues_created,
        merged,
    )
    return result


def _generate_issues_from_clusters(
    *,
    payload: IssueDetectionRunRequest,
    clusters: list[IssueCluster],
    response_step: str,
    llm_client: LlmClient | None,
    job_id: Any | None,
    cluster_run_id: Any | None = None,
    allow_existing_issue_reuse: bool = True,
    created_issue_ids: list[int] | None = None,
) -> IssueDetectionRunResponse:
    client = llm_client
    if client is None:
        client = LlmClient(_build_issue_detection_llm_config())
    created = 0
    assigned = 0
    low_confidence = 0
    pending = 0
    failed = 0
    rejected_clusters: list[dict[str, Any]] = []
    for cluster in clusters[: settings.issue_detection_max_clusters_per_run]:
        logger.warning(
            "Issue detection LLM cluster started: cluster_id=%s topic=%s subtopic=%s window=%s..%s members=%s cohesion=%s",
            cluster.cluster_id,
            cluster.primary_topic,
            cluster.subtopic,
            cluster.window_start.isoformat() if cluster.window_start else None,
            cluster.window_end.isoformat() if cluster.window_end else None,
            len(cluster.members),
            round(cluster.cohesion, 4),
        )
        failure_reasons: list[str] = []
        result = _generate_issue_metadata_with_retries(
            cluster,
            client=client,
            job_id=job_id,
            failure_reasons=failure_reasons,
        )
        content_ids = [int(item["id"]) for item in cluster.members]
        if result is None:
            failure_reason = failure_reasons[-1] if failure_reasons else "llm_generation_failed"
            logger.warning(
                "Issue detection LLM cluster failed after retries: cluster_id=%s members=%s failure_reason=%s",
                cluster.cluster_id,
                len(content_ids),
                failure_reason,
            )
            mark_cluster_failed(
                content_ids=content_ids,
                assignment_version=settings.issue_detection_assignment_version,
            )
            _record_cluster_assignment_decision_safely(
                cluster_run_id=cluster_run_id,
                cluster=cluster,
                candidate_match=None,
                final_issue_id=None,
                decision="REJECTED",
            )
            if cluster_run_id is not None:
                update_cluster_preview_snapshot_status(
                    cluster_run_id=cluster_run_id,
                    cluster_id=cluster.cluster_id,
                    status="FAILED",
                    rejection_reason=failure_reason[:500],
                )
            failed += len(content_ids)
            continue
        if not result["is_valid_issue"]:
            rejection_reason = str(result.get("reason") or "LLM menilai cluster bukan issue valid.").strip()[:500]
            logger.warning(
                "Issue detection LLM cluster low confidence: cluster_id=%s members=%s is_valid_issue=%s is_single_event=%s issue_scope=%s reason=%s",
                cluster.cluster_id,
                len(content_ids),
                result.get("is_valid_issue"),
                result.get("is_single_event"),
                result.get("issue_scope"),
                rejection_reason,
            )
            mark_cluster_low_confidence(
                content_ids=content_ids,
                assignment_version=settings.issue_detection_assignment_version,
            )
            _record_cluster_assignment_decision_safely(
                cluster_run_id=cluster_run_id,
                cluster=cluster,
                candidate_match=None,
                final_issue_id=None,
                decision="LOW_CONFIDENCE",
            )
            if cluster_run_id is not None:
                update_cluster_preview_snapshot_status(
                    cluster_run_id=cluster_run_id,
                    cluster_id=cluster.cluster_id,
                    status="REJECTED",
                    rejection_reason=rejection_reason,
                )
            rejected_clusters.append(
                {
                    "cluster_id": cluster.cluster_id,
                    "members": len(content_ids),
                    "reason": rejection_reason,
                }
            )
            low_confidence += len(content_ids)
            continue
        result = {**result, **_cluster_event_metadata(cluster)}
        issue_representation_embedding = _encode_texts(
            [_build_embedding_input(_canonical_issue_representation_text(result))]
        )[0]
        member_results = _score_cluster_members_against_issue(
            cluster,
            issue_representation_embedding,
            issue_metadata=result,
        )
        assigned_members = [item for item in member_results if item["assignment_status"] == "ASSIGNED"]
        existing_match = (
            _best_cluster_issue_match(
                cluster=cluster,
                issue_metadata=result,
                representation_embedding=issue_representation_embedding,
                platform=payload.platform,
                source_type=cluster.source_type,
            )
            if allow_existing_issue_reuse
            else None
        )
        existing_match_is_assignable = _is_existing_issue_match_assignable(existing_match)
        if existing_match is not None and existing_match_is_assignable:
            issue_id = int(existing_match["issue_id"])
            target_issue = dict(existing_match.get("target_issue") or {})
            target_embedding = list(
                target_issue.get("canonical_embedding")
                or target_issue.get("centroid_embedding")
                or issue_representation_embedding
            )
            member_results_for_existing_issue = _score_cluster_members_against_issue(
                cluster,
                target_embedding,
                issue_metadata=target_issue,
                similarity_source="EXISTING_ISSUE_CENTROID",
                assignment_reason_prefix="cluster_reused_existing_issue",
            )
            persisted = apply_issue_assignment_results(
                issue_id=issue_id,
                cluster_id=cluster.cluster_id,
                assignment_version=settings.issue_detection_assignment_version,
                results=member_results_for_existing_issue,
                force_reprocess=payload.force_reprocess,
            )
            _record_cluster_assignment_decision_safely(
                cluster_run_id=cluster_run_id,
                cluster=cluster,
                candidate_match=existing_match,
                final_issue_id=issue_id if persisted["assigned"] > 0 else None,
                decision="REUSE_EXISTING",
            )
            if bool(existing_match.get("reopen_candidate")) and persisted["assigned"] > 0:
                reopen_closed_issue(
                    issue_id=issue_id,
                    reason="reopen_closed_issue_by_strong_cluster_match",
                )
                logger.warning(
                    "Issue detection closed issue reopened: cluster_id=%s issue_id=%s merge_score=%.4f shared_case_anchors=%s conflict_reasons=%s reason=%s",
                    cluster.cluster_id,
                    issue_id,
                    float(existing_match.get("merge_score") or 0.0),
                    existing_match.get("shared_case_anchors"),
                    existing_match.get("event_consistency_reasons"),
                    "reopen_closed_issue_by_strong_cluster_match",
                )
            refresh_issue_metadata(
                issue_id=issue_id,
                assignment_version=settings.issue_detection_assignment_version,
            )
            assigned += persisted["assigned"]
            low_confidence += persisted["low_confidence"]
            pending += persisted["pending"]
            if cluster_run_id is not None:
                update_cluster_preview_snapshot_status(
                    cluster_run_id=cluster_run_id,
                    cluster_id=cluster.cluster_id,
                    status="GENERATED",
                    generated_issue_id=issue_id,
                )
            logger.warning(
                "Issue detection cluster assigned to existing issue: cluster_id=%s issue_id=%s similarity=%.4f shared_case_anchors=%s conflict_reasons=%s assigned=%s low_confidence=%s pending=%s reopen_candidate=%s",
                cluster.cluster_id,
                issue_id,
                existing_match["similarity"],
                existing_match["shared_case_anchors"],
                existing_match["event_consistency_reasons"],
                persisted["assigned"],
                persisted["low_confidence"],
                persisted["pending"],
                bool(existing_match.get("reopen_candidate")),
            )
            continue
        if existing_match is not None:
            logger.warning(
                "Issue detection cluster existing issue skipped after compatibility gate: cluster_id=%s issue_id=%s similarity=%.4f relation_type=%s case_anchor_compatible=%s shared_case_anchors=%s conflict_reasons=%s",
                cluster.cluster_id,
                existing_match["issue_id"],
                existing_match["similarity"],
                existing_match.get("relation_type"),
                existing_match.get("case_anchor_compatible"),
                existing_match.get("shared_case_anchors"),
                existing_match.get("event_consistency_reasons"),
            )
        if cluster.source_type == "MICRO_CLUSTER":
            persisted = apply_issue_assignment_results(
                issue_id=None,
                cluster_id=cluster.cluster_id,
                assignment_version=settings.issue_detection_assignment_version,
                results=_results_without_issue_assignment(
                    member_results,
                    reason_prefix="micro_cluster_no_same_event_reuse",
                ),
                force_reprocess=False,
            )
            _record_cluster_assignment_decision_safely(
                cluster_run_id=cluster_run_id,
                cluster=cluster,
                candidate_match=existing_match,
                final_issue_id=None,
                decision="LOW_CONFIDENCE",
            )
            low_confidence += persisted["low_confidence"]
            pending += persisted["pending"]
            continue
        if len(assigned_members) < settings.issue_detection_cluster_min_contents:
            rejection_reason = (
                f"Assigned members {len(assigned_members)} di bawah minimum "
                f"{settings.issue_detection_cluster_min_contents} setelah scoring representasi issue."
            )
            logger.warning(
                "Issue detection cluster rejected after issue representation scoring: cluster_id=%s assigned_members=%s min_contents=%s",
                cluster.cluster_id,
                len(assigned_members),
                settings.issue_detection_cluster_min_contents,
            )
            persisted = apply_issue_assignment_results(
                issue_id=None,
                cluster_id=cluster.cluster_id,
                assignment_version=settings.issue_detection_assignment_version,
                results=_results_without_issue_assignment(
                    member_results,
                    reason_prefix="cluster_rejected_before_issue_creation",
                ),
                force_reprocess=payload.force_reprocess,
            )
            _record_cluster_assignment_decision_safely(
                cluster_run_id=cluster_run_id,
                cluster=cluster,
                candidate_match=existing_match,
                final_issue_id=None,
                decision="LOW_CONFIDENCE",
            )
            if cluster_run_id is not None:
                update_cluster_preview_snapshot_status(
                    cluster_run_id=cluster_run_id,
                    cluster_id=cluster.cluster_id,
                    status="REJECTED",
                    rejection_reason=rejection_reason,
                )
            rejected_clusters.append(
                {
                    "cluster_id": cluster.cluster_id,
                    "members": len(content_ids),
                    "reason": rejection_reason,
                }
            )
            low_confidence += persisted["low_confidence"]
            pending += persisted["pending"]
            continue
        issue_id = create_issue(
            name=result["issue_name"],
            issue_scope=result["issue_scope"],
            primary_topic=cluster.primary_topic,
            subtopic=cluster.subtopic,
            centroid_embedding=issue_representation_embedding,
            canonical_embedding=issue_representation_embedding,
            prompt_version=settings.issue_detection_prompt_version,
            content_count=len(assigned_members),
            event_type=result.get("event_type"),
            main_entity=result.get("main_entity"),
            location=result.get("location"),
            event_date=result.get("event_date"),
            canonical_event_summary=result.get("canonical_event_summary"),
        )
        persisted = apply_issue_assignment_results(
            issue_id=issue_id,
            cluster_id=cluster.cluster_id,
            assignment_version=settings.issue_detection_assignment_version,
            results=member_results,
            force_reprocess=payload.force_reprocess,
        )
        if issue_id is not None:
            if created_issue_ids is not None:
                created_issue_ids.append(int(issue_id))
            _record_cluster_assignment_decision_safely(
                cluster_run_id=cluster_run_id,
                cluster=cluster,
                candidate_match=existing_match,
                final_issue_id=issue_id,
                decision="CREATE_NEW",
            )
            refresh_issue_metadata(
                issue_id=issue_id,
                assignment_version=settings.issue_detection_assignment_version,
                canonical_embedding=issue_representation_embedding,
            )
            created += 1
            assigned += persisted["assigned"]
            low_confidence += persisted["low_confidence"]
            pending += persisted["pending"]
            if cluster_run_id is not None:
                update_cluster_preview_snapshot_status(
                    cluster_run_id=cluster_run_id,
                    cluster_id=cluster.cluster_id,
                    status="GENERATED",
                    generated_issue_id=issue_id,
                )
            logger.warning(
                "Issue detection issue created: issue_id=%s cluster_id=%s assigned=%s low_confidence=%s pending=%s name=%s",
                issue_id,
                cluster.cluster_id,
                persisted["assigned"],
                persisted["low_confidence"],
                persisted["pending"],
                result["issue_name"],
            )

    logger.warning(
        "Issue detection issue generation finished: platform=%s clusters=%s issues_created=%s assigned=%s low_confidence=%s pending=%s failed=%s",
        payload.platform,
        len(clusters),
        created,
        assigned,
        low_confidence,
        pending,
        failed,
    )
    return IssueDetectionRunResponse(
        step=response_step,  # type: ignore[arg-type]
        processed=sum(len(cluster.members) for cluster in clusters),
        clusters=len(clusters),
        issues_created=created,
        assigned=assigned,
        pending=pending,
        low_confidence=low_confidence,
        failed=failed,
        rejected_clusters=rejected_clusters,
    )


def _results_without_issue_assignment(
    results: list[dict[str, Any]],
    *,
    reason_prefix: str,
) -> list[dict[str, Any]]:
    normalized: list[dict[str, Any]] = []
    for item in results:
        similarity = float(item.get("similarity") or 0.0)
        if similarity >= settings.issue_detection_member_borderline_threshold:
            status = "LOW_CONFIDENCE"
            relation_type = "LOW_CONFIDENCE"
        else:
            status = "PENDING"
            relation_type = "REJECTED"
        normalized.append(
            {
                **item,
                "assignment_status": status,
                "relation_type": relation_type,
                "assignment_reason": f"{reason_prefix}:{item.get('assignment_reason') or 'no_issue_selected'}",
            }
        )
    return normalized


def _record_cluster_assignment_decision_safely(
    *,
    cluster_run_id: Any | None,
    cluster: IssueCluster,
    candidate_match: dict[str, Any] | None,
    final_issue_id: int | None,
    decision: str,
) -> None:
    try:
        record_cluster_assignment_decision(
            cluster_run_id=cluster_run_id,
            cluster_id=cluster.cluster_id,
            cluster_source=cluster.source_type,
            candidate_issue_id=int(candidate_match["issue_id"]) if candidate_match else None,
            final_issue_id=final_issue_id,
            decision=decision,
            similarity=float(candidate_match["similarity"]) if candidate_match else None,
            canonical_similarity=float(candidate_match["canonical_similarity"]) if candidate_match else None,
            centroid_similarity=float(candidate_match["centroid_similarity"]) if candidate_match else None,
            event_consistency_status=str(candidate_match.get("event_consistency_status"))
            if candidate_match
            and candidate_match.get("event_consistency_status") is not None
            else None,
            event_consistency_reasons=list(candidate_match.get("event_consistency_reasons") or [])
            if candidate_match
            else [],
            shared_case_anchors=list(candidate_match.get("shared_case_anchors") or [])
            if candidate_match
            else [],
            assignment_version=settings.issue_detection_assignment_version,
        )
    except Exception:
        logger.exception(
            "Issue detection cluster assignment audit failed: cluster_id=%s decision=%s final_issue_id=%s",
            cluster.cluster_id,
            decision,
            final_issue_id,
        )


def run_issue_detection_pipeline(
    payload: IssueDetectionRunRequest,
    *,
    llm_client: LlmClient | None = None,
    job_id: Any | None = None,
) -> IssueDetectionRunResponse:
    logger.warning(
        "Issue detection pipeline started: platform=%s batch_size=%s force_reprocess=%s",
        payload.platform,
        payload.batch_size,
        payload.force_reprocess,
    )
    embeddings = generate_pending_embeddings(payload)
    logger.warning("Issue detection pipeline step finished: step=%s result=%s", embeddings.step, embeddings.model_dump(mode="json"))
    clustering = cluster_pending_contents(payload)
    logger.warning("Issue detection pipeline step finished: step=%s result=%s", clustering.step, clustering.model_dump(mode="json"))
    generated = generate_issues(payload, llm_client=llm_client, job_id=job_id)
    logger.warning("Issue detection pipeline step finished: step=%s result=%s", generated.step, generated.model_dump(mode="json"))
    merged = int(getattr(generated, "issues_updated", 0) or 0)
    lifecycle = update_issue_lifecycle(payload)
    logger.warning("Issue detection pipeline step finished: step=%s result=%s", lifecycle.step, lifecycle.model_dump(mode="json"))
    logger.warning(
        "Issue detection pipeline finished: platform=%s processed=%s assigned=%s clusters=%s issues_created=%s merged=%s issues_updated=%s",
        payload.platform,
        embeddings.processed + generated.processed,
        generated.assigned,
        generated.clusters,
        generated.issues_created,
        merged,
        lifecycle.issues_updated,
    )
    return IssueDetectionRunResponse(
        step="run_issue_detection_pipeline",
        processed=embeddings.processed + generated.processed,
        assigned=generated.assigned,
        pending=generated.pending,
        low_confidence=generated.low_confidence,
        failed=embeddings.failed + generated.failed,
        clusters=generated.clusters,
        issues_created=generated.issues_created,
        issues_updated=lifecycle.issues_updated + merged,
        rejected_clusters=generated.rejected_clusters,
    )


def run_cluster_preview_pipeline(
    payload: IssueDetectionRunRequest,
    *,
    job_id: Any | None = None,
) -> IssueDetectionRunResponse:
    logger.warning(
        "Issue detection preview pipeline started: platform=%s batch_size=%s force_reprocess=%s",
        payload.platform,
        payload.batch_size,
        payload.force_reprocess,
    )
    embeddings = generate_pending_embeddings(payload)
    clusters = _cluster_pending(payload)
    range_start, range_end = _cluster_range(payload)
    cluster_payloads = [_cluster_snapshot_payload(cluster) for cluster in clusters]
    cluster_run_id = None
    if not payload.force_reprocess:
        cluster_run_id = find_reusable_cluster_preview_run(
            platform=payload.platform,
            embedding_model=settings.issue_detection_embedding_model,
            embedding_version=settings.issue_detection_embedding_version,
            assignment_version=settings.issue_detection_assignment_version,
            backfill_mode=payload.backfill_mode,
            range_start=range_start,
            range_end=range_end,
            source_job_id=job_id,
            payload=payload.model_dump(mode="json"),
            clusters=cluster_payloads,
        )
    if cluster_run_id is None:
        clusters = _annotate_duplicate_preview_clusters(clusters, payload)
        cluster_payloads = [_cluster_snapshot_payload(cluster) for cluster in clusters]
        cluster_run_id = create_cluster_preview_run(
            platform=payload.platform,
            embedding_model=settings.issue_detection_embedding_model,
            embedding_version=settings.issue_detection_embedding_version,
            assignment_version=settings.issue_detection_assignment_version,
            backfill_mode=payload.backfill_mode,
            range_start=range_start,
            range_end=range_end,
            source_job_id=job_id,
            payload=payload.model_dump(mode="json"),
            clusters=cluster_payloads,
        )
    else:
        logger.warning(
            "Issue detection preview pipeline reused existing run: platform=%s cluster_run_id=%s clusters=%s",
            payload.platform,
            cluster_run_id,
            len(clusters),
        )
    logger.warning(
        "Issue detection preview pipeline finished: platform=%s processed=%s pending=%s clusters=%s cluster_run_id=%s",
        payload.platform,
        embeddings.processed + sum(len(cluster.members) for cluster in clusters),
        0,
        len(clusters),
        cluster_run_id,
    )
    return IssueDetectionRunResponse(
        step="run_cluster_preview_pipeline",
        processed=embeddings.processed + sum(len(cluster.members) for cluster in clusters),
        pending=0,
        failed=embeddings.failed,
        clusters=len(clusters),
    )


def _annotate_duplicate_preview_clusters(
    clusters: list[IssueCluster],
    payload: IssueDetectionRunRequest,
) -> list[IssueCluster]:
    if payload.force_reprocess or not clusters:
        return clusters
    existing_fingerprints = list_cluster_member_fingerprint_statuses(
        platform=payload.platform,
        embedding_model=settings.issue_detection_embedding_model,
        embedding_version=settings.issue_detection_embedding_version,
        assignment_version=settings.issue_detection_assignment_version,
    )
    annotated: list[IssueCluster] = []
    for cluster in clusters:
        fingerprint = _cluster_member_fingerprint(cluster.members)
        previous_status = existing_fingerprints.get(fingerprint)
        if previous_status is None:
            annotated.append(cluster)
            continue
        status = _duplicate_preview_status(previous_status)
        logger.warning(
            "Issue detection preview cluster duplicate fingerprint annotated: cluster_id=%s fingerprint=%s previous_status=%s status=%s member_count=%s",
            cluster.cluster_id,
            fingerprint,
            previous_status,
            status,
            len(cluster.members),
        )
        annotated.append(replace(cluster, preview_status=status))
    return annotated


def _duplicate_preview_status(previous_status: str) -> str:
    if previous_status in {"PREVIEW", "GENERATING", "FAILED"}:
        return "PREVIEW"
    if previous_status in {"GENERATED", "ALREADY_PROCESSED"}:
        return "ALREADY_PROCESSED"
    if previous_status in {"REJECTED", "PREVIOUSLY_REJECTED"}:
        return "PREVIOUSLY_REJECTED"
    return "ALREADY_PREVIEWED"


def get_issue_detail_with_cluster_view(*, issue_id: int, platform: str, assignment_version: str) -> dict[str, Any]:
    detail = get_social_issue_detail(
        issue_id=issue_id,
        platform=platform,
        assignment_version=assignment_version,
    )
    detail["cluster_view"] = _build_issue_cluster_view(detail.get("contents", []))
    detail["cluster_diagnostics"] = _build_issue_cluster_diagnostics(detail.get("contents", []))
    for item in detail.get("contents", []):
        item.pop("embedding", None)
    return detail


def get_pending_cluster_preview(*, platform: str, limit: int) -> dict[str, Any]:
    run = get_latest_cluster_preview_run(
        platform=platform,
        embedding_model=settings.issue_detection_embedding_model,
        embedding_version=settings.issue_detection_embedding_version,
        assignment_version=settings.issue_detection_assignment_version,
    )
    if run is None:
        return _legacy_pending_cluster_preview(platform=platform, limit=limit)

    stored_clusters = list_cluster_preview_snapshots(
        cluster_run_id=run["id"],
        limit=limit,
        statuses=["PREVIEW", "ALREADY_PREVIEWED", "PREVIOUSLY_REJECTED", "ALREADY_PROCESSED"],
    )
    clusters = [_cluster_from_stored(item) for item in stored_clusters]
    overall_contents: list[dict[str, Any]] = []
    items: list[dict[str, Any]] = []
    for cluster, stored in zip(clusters, stored_clusters, strict=True):
        cluster_contents = _cluster_contents_for_view(cluster)
        overall_contents.extend(cluster_contents)
        item = _preview_item_from_cluster(cluster, cluster_contents=cluster_contents)
        item["cluster_run_id"] = str(run["id"])
        item["status"] = stored.get("status") or "PREVIEW"
        item["generated_issue_id"] = stored.get("generated_issue_id")
        item["rejection_reason"] = stored.get("rejection_reason")
        items.append(item)
    return {
        "cluster_run_id": run["id"],
        "created_at": run["created_at"],
        "range_start": run["range_start"],
        "range_end": run["range_end"],
        "backfill_mode": run["backfill_mode"],
        "cluster_count": len(items),
        "content_count": len(overall_contents),
        "overall_view": _build_pending_cluster_overall_view(overall_contents),
        "items": items,
    }


def get_pending_cluster_preview_detail(*, platform: str, cluster_id: str) -> dict[str, Any]:
    run = get_latest_cluster_preview_run(
        platform=platform,
        embedding_model=settings.issue_detection_embedding_model,
        embedding_version=settings.issue_detection_embedding_version,
        assignment_version=settings.issue_detection_assignment_version,
    )
    if run is None:
        return _legacy_pending_cluster_preview_detail(platform=platform, cluster_id=cluster_id)

    stored_clusters = list_cluster_preview_snapshots(
        cluster_run_id=run["id"],
        limit=1,
        cluster_ids=[cluster_id],
    )
    if stored_clusters:
        stored = stored_clusters[0]
        cluster = _cluster_from_stored(stored)
        cluster_contents = _cluster_contents_for_view(cluster, include_published_at=True)
        item = _preview_item_from_cluster(cluster, cluster_contents=cluster_contents)
        item["cluster_run_id"] = str(run["id"])
        item["status"] = stored.get("status") or "PREVIEW"
        item["generated_issue_id"] = stored.get("generated_issue_id")
        item["rejection_reason"] = stored.get("rejection_reason")
        item["members"] = [
            {
                "content_id": content["content_id"],
                "author_username": content.get("author_username"),
                "caption": content.get("caption"),
                "published_at": content.get("published_at"),
                "cluster_probability": content.get("cluster_probability"),
                "cluster_outlier_score": content.get("cluster_outlier_score"),
                "issue_assignment_status": content.get("issue_assignment_status"),
                "primary_topic": content.get("primary_topic"),
                "subtopic": content.get("subtopic"),
                "main_entity": content.get("main_entity"),
                "main_event": content.get("main_event"),
                "location": content.get("location"),
                "event_date": content.get("event_date"),
            }
            for content in cluster_contents
        ]
        return item
    raise SocialIssueNotFoundError("Cluster preview tidak ditemukan untuk platform ini.")


def _legacy_pending_cluster_preview(*, platform: str, limit: int) -> dict[str, Any]:
    stored_clusters = list_pending_clusters(
        platform=platform,
        embedding_model=settings.issue_detection_embedding_model,
        embedding_version=settings.issue_detection_embedding_version,
        assignment_version=settings.issue_detection_assignment_version,
        limit=limit,
    )
    clusters = [_cluster_from_stored(item) for item in stored_clusters]
    overall_contents: list[dict[str, Any]] = []
    items: list[dict[str, Any]] = []
    for cluster in clusters:
        cluster_contents = _cluster_contents_for_view(cluster)
        overall_contents.extend(cluster_contents)
        items.append(_preview_item_from_cluster(cluster, cluster_contents=cluster_contents))
    return {
        "cluster_run_id": None,
        "created_at": None,
        "range_start": None,
        "range_end": None,
        "backfill_mode": None,
        "cluster_count": len(items),
        "content_count": len(overall_contents),
        "overall_view": _build_pending_cluster_overall_view(overall_contents),
        "items": items,
    }


def _legacy_pending_cluster_preview_detail(*, platform: str, cluster_id: str) -> dict[str, Any]:
    stored_clusters = list_pending_clusters(
        platform=platform,
        embedding_model=settings.issue_detection_embedding_model,
        embedding_version=settings.issue_detection_embedding_version,
        assignment_version=settings.issue_detection_assignment_version,
        limit=100,
    )
    for item in stored_clusters:
        if str(item["cluster_id"]) != cluster_id:
            continue
        cluster = _cluster_from_stored(item)
        cluster_contents = _cluster_contents_for_view(cluster, include_published_at=True)
        preview = _preview_item_from_cluster(cluster, cluster_contents=cluster_contents)
        preview["members"] = [
            {
                "content_id": content["content_id"],
                "author_username": content.get("author_username"),
                "caption": content.get("caption"),
                "published_at": content.get("published_at"),
                "cluster_probability": content.get("cluster_probability"),
                "cluster_outlier_score": content.get("cluster_outlier_score"),
                "issue_assignment_status": content.get("issue_assignment_status"),
                "primary_topic": content.get("primary_topic"),
                "subtopic": content.get("subtopic"),
                "main_entity": content.get("main_entity"),
                "main_event": content.get("main_event"),
                "location": content.get("location"),
                "event_date": content.get("event_date"),
            }
            for content in cluster_contents
        ]
        return preview
    raise SocialIssueNotFoundError("Cluster preview tidak ditemukan untuk platform ini.")


def _cluster_contents_for_view(
    cluster: IssueCluster,
    *,
    include_published_at: bool = False,
) -> list[dict[str, Any]]:
    contents: list[dict[str, Any]] = []
    for member in cluster.members:
        content = {
            "content_id": int(member["id"]),
            "author_username": member.get("author_username"),
            "caption": member.get("caption_clean"),
            "issue_assignment_status": member.get("assignment_status") or "PENDING",
            "similarity": None,
            "similarity_source": member.get("similarity_source"),
            "event_consistency_status": member.get("event_consistency_status"),
            "cluster_probability": member.get("cluster_probability"),
            "cluster_outlier_score": member.get("cluster_outlier_score"),
            "embedding": member.get("embedding"),
            "primary_topic": member.get("primary_topic") or cluster.primary_topic,
            "subtopic": member.get("subtopic") or cluster.subtopic,
            "main_entity": member.get("main_entity"),
            "main_event": member.get("main_event"),
            "location": member.get("location"),
            "event_date": member.get("event_date"),
            "cluster_id": cluster.cluster_id,
        }
        if include_published_at:
            content["published_at"] = member.get("published_at")
        contents.append(content)
    return contents


def _preview_item_from_cluster(
    cluster: IssueCluster,
    *,
    cluster_contents: list[dict[str, Any]],
) -> dict[str, Any]:
    representative_captions = [
        str(member.get("caption_clean") or "")
        for member in _representative_members(cluster.members, cluster.centroid)[:3]
        if str(member.get("caption_clean") or "").strip()
    ]
    return {
        "cluster_run_id": None,
        "cluster_id": cluster.cluster_id,
        "primary_topic": cluster.primary_topic,
        "subtopic": cluster.subtopic,
        "status": "PREVIEW",
        "generated_issue_id": None,
        "member_count": len(cluster.members),
        "mean_similarity": cluster.mean_pairwise_similarity,
        "min_similarity": cluster.min_pairwise_similarity,
        "p10_similarity": cluster.p10_pairwise_similarity,
        "mean_cluster_probability": _mean_or_none(
            [member.get("cluster_probability") for member in cluster.members]
        ),
        "max_cluster_outlier_score": _max_or_none(
            [member.get("cluster_outlier_score") for member in cluster.members]
        ),
        "representative_captions": representative_captions,
        "cluster_view": _build_issue_cluster_view(cluster_contents),
    }


def update_issue_lifecycle(payload: IssueDetectionRunRequest | None = None) -> IssueDetectionRunResponse:
    del payload
    logger.warning(
        "Issue detection lifecycle started: cooling_down_after_hours=%s close_after_hours=%s",
        settings.issue_detection_cooling_down_after_hours,
        settings.issue_detection_close_after_hours,
    )
    result = update_issue_lifecycle_statuses(
        cooling_down_after_hours=settings.issue_detection_cooling_down_after_hours,
        close_after_hours=settings.issue_detection_close_after_hours,
    )
    logger.warning(
        "Issue detection lifecycle finished: cooling_down=%s closed=%s",
        result["cooling_down"],
        result["closed"],
    )
    return IssueDetectionRunResponse(
        step="update_issue_lifecycle",
        issues_updated=result["cooling_down"] + result["closed"],
    )


def detect_and_merge_existing_issues(
    *,
    llm_client: LlmClient | None = None,
    eligible_issue_ids: set[int] | list[int] | tuple[int, ...] | None = None,
) -> int:
    issues = list_merge_candidate_issues(
        window_days=settings.issue_detection_merge_window_days,
        limit=settings.issue_detection_max_clusters_per_run * 20,
    )
    if eligible_issue_ids is not None:
        eligible_ids = {int(issue_id) for issue_id in eligible_issue_ids}
        issues = [issue for issue in issues if int(issue["id"]) in eligible_ids]
    merged_count = 0
    evaluated_pair_count = 0
    merge_candidate_count = 0
    do_not_merge_count = 0
    skipped_consumed_count = 0
    skipped_guard_count = 0
    skipped_after_merge_count = 0
    consumed: set[int] = set()
    for left_index, left in enumerate(issues):
        left_id = int(left["id"])
        if left_id in consumed:
            for skipped_right in issues[left_index + 1 :]:
                skipped_right_id = int(skipped_right["id"])
                if skipped_right_id == left_id:
                    continue
                skipped_consumed_count += 1
                logger.warning(
                    "Issue detection normal merge pair skipped: left_issue_id=%s right_issue_id=%s reason=left_consumed",
                    left_id,
                    skipped_right_id,
                )
            continue
        for right_index, right in enumerate(issues[left_index + 1 :], start=left_index + 1):
            right_id = int(right["id"])
            if right_id in consumed:
                skipped_consumed_count += 1
                logger.warning(
                    "Issue detection normal merge pair skipped: left_issue_id=%s right_issue_id=%s reason=right_consumed",
                    left_id,
                    right_id,
                )
                continue
            outcome = _evaluate_issue_merge_pair(
                left,
                right,
                llm_client=llm_client,
                auto_merge_reason="auto_merge_by_embedding_and_metadata",
                llm_auto_merge_reason="llm_validated_ambiguous_merge",
                record_final_do_not_merge=False,
                do_not_merge_reason="incremental_merge_do_not_merge",
            )
            if outcome["action"] == "SKIPPED_HISTORY":
                skipped_guard_count += 1
                logger.warning(
                    "Issue detection normal merge pair skipped: left_issue_id=%s right_issue_id=%s reason=guarded_by_previous_do_not_merge",
                    left_id,
                    right_id,
                )
                continue
            evaluated_pair_count += 1
            if outcome["action"] == "MERGE_CANDIDATE":
                merge_candidate_count += 1
            elif outcome["action"] == "DO_NOT_MERGE":
                do_not_merge_count += 1
            logger.warning(
                "Issue detection normal merge pair evaluated: left_issue_id=%s right_issue_id=%s decision=%s merge_score=%s reason=%s shared_case_anchors=%s conflict_reasons=%s",
                left_id,
                right_id,
                outcome["action"],
                outcome.get("merge_score"),
                outcome.get("reason"),
                outcome.get("shared_case_anchors") or [],
                outcome.get("conflict_reasons") or [],
            )
            if outcome["action"] == "AUTO_MERGE":
                consumed.add(int(outcome["source_issue_id"]))
                merged_count += 1
                remaining_right_ids = [int(issue["id"]) for issue in issues[right_index + 1 :]]
                skipped_after_merge_count += len(remaining_right_ids)
                for skipped_right_id in remaining_right_ids:
                    logger.warning(
                        "Issue detection normal merge pair skipped: left_issue_id=%s right_issue_id=%s reason=loop_break_after_merge merged_survivor_issue_id=%s merged_source_issue_id=%s",
                        left_id,
                        skipped_right_id,
                        outcome["survivor_issue_id"],
                        outcome["source_issue_id"],
                    )
                break
    logger.warning(
        "Issue detection normal merge reconciliation finished: eligible_issue_count=%s evaluated_pair_count=%s auto_merge_count=%s merge_candidate_count=%s do_not_merge_count=%s skipped_consumed_count=%s skipped_guard_count=%s skipped_after_merge_count=%s",
        len(issues),
        evaluated_pair_count,
        merged_count,
        merge_candidate_count,
        do_not_merge_count,
        skipped_consumed_count,
        skipped_guard_count,
        skipped_after_merge_count,
    )
    return merged_count


def _capture_preexisting_issue_ids() -> set[int]:
    issues = list_merge_candidate_issues(
        window_days=settings.issue_detection_merge_window_days,
        limit=settings.issue_detection_max_clusters_per_run * 20,
    )
    issue_ids = {int(issue["id"]) for issue in issues}
    logger.warning(
        "Issue detection preexisting issue snapshot captured: preexisting_snapshot_count=%s",
        len(issue_ids),
    )
    return issue_ids


def _reconcile_new_issues_with_preexisting(
    *,
    new_issue_ids: list[int],
    preexisting_issue_ids: set[int],
    llm_client: LlmClient | None,
    job_id: Any | None,
) -> int:
    normalized_new_ids = [int(issue_id) for issue_id in new_issue_ids]
    normalized_preexisting_ids = {int(issue_id) for issue_id in preexisting_issue_ids}
    if not normalized_new_ids or not normalized_preexisting_ids:
        logger.warning(
            "Issue detection new-preexisting reconciliation skipped: job_id=%s preexisting_snapshot_count=%s new_this_cycle_count=%s reason=empty_side",
            job_id,
            len(normalized_preexisting_ids),
            len(normalized_new_ids),
        )
        return 0

    loaded_issues = list_issues_by_ids(issue_ids=set(normalized_new_ids) | normalized_preexisting_ids)
    issue_by_id = {int(issue["id"]): issue for issue in loaded_issues}
    surviving_preexisting = [
        issue_by_id[issue_id]
        for issue_id in sorted(normalized_preexisting_ids)
        if issue_id in issue_by_id
    ]
    merged_count = 0
    candidate_pair_count = 0
    evaluated_pair_count = 0
    auto_merge_count = 0
    merge_candidate_count = 0
    do_not_merge_count = 0
    skipped_count = 0
    consumed_new_ids: set[int] = set()

    for new_issue_id in normalized_new_ids:
        if new_issue_id in consumed_new_ids:
            skipped_count += 1
            continue
        new_issue = issue_by_id.get(new_issue_id)
        if new_issue is None:
            skipped_count += 1
            logger.warning(
                "Issue detection new-preexisting reconciliation skipped: job_id=%s new_issue_id=%s reason=new_issue_not_eligible",
                job_id,
                new_issue_id,
            )
            continue
        ranked_candidates = _rank_preexisting_issue_candidates(
            new_issue,
            surviving_preexisting,
            top_k=settings.issue_merge_backfill_top_k,
        )
        candidate_pair_count += len(ranked_candidates)
        if not ranked_candidates:
            skipped_count += 1
            logger.warning(
                "Issue detection new-preexisting reconciliation skipped: job_id=%s new_issue_id=%s reason=no_preexisting_candidates",
                job_id,
                new_issue_id,
            )
            continue
        for preexisting_issue, candidate_similarity in ranked_candidates:
            preexisting_issue_id = int(preexisting_issue["id"])
            outcome = _evaluate_issue_merge_pair(
                new_issue,
                preexisting_issue,
                llm_client=llm_client,
                auto_merge_reason="job5_new_issue_merged_into_preexisting",
                llm_auto_merge_reason="job5_llm_validated_new_issue_merged_into_preexisting",
                record_final_do_not_merge=False,
                do_not_merge_reason="job5_new_preexisting_do_not_merge",
                preferred_survivor_issue_id=preexisting_issue_id,
            )
            if outcome["action"] == "SKIPPED_HISTORY":
                skipped_count += 1
                logger.warning(
                    "Issue detection new-preexisting pair skipped: job_id=%s new_issue_id=%s preexisting_issue_id=%s reason=guarded_by_previous_do_not_merge",
                    job_id,
                    new_issue_id,
                    preexisting_issue_id,
                )
                continue
            evaluated_pair_count += 1
            if outcome["action"] == "MERGE_CANDIDATE":
                merge_candidate_count += 1
            elif outcome["action"] == "DO_NOT_MERGE":
                do_not_merge_count += 1
            logger.warning(
                "Issue detection new-preexisting pair evaluated: job_id=%s new_issue_id=%s preexisting_issue_id=%s new_issue_scope=%s preexisting_issue_scope=%s candidate_similarity=%.4f merge_score=%s decision=%s new_event_date=%s new_event_start_date=%s new_event_end_date=%s preexisting_event_date=%s preexisting_event_start_date=%s preexisting_event_end_date=%s temporal_relation=%s shared_case_anchors=%s conflict_reasons=%s reason=%s survivor_issue_id=%s source_issue_id=%s",
                job_id,
                new_issue_id,
                preexisting_issue_id,
                new_issue.get("issue_scope"),
                preexisting_issue.get("issue_scope"),
                candidate_similarity,
                outcome.get("merge_score"),
                outcome["action"],
                new_issue.get("event_date"),
                new_issue.get("event_start_date"),
                new_issue.get("event_end_date"),
                preexisting_issue.get("event_date"),
                preexisting_issue.get("event_start_date"),
                preexisting_issue.get("event_end_date"),
                _specific_event_temporal_relation(new_issue, preexisting_issue),
                outcome.get("shared_case_anchors") or [],
                outcome.get("conflict_reasons") or [],
                outcome.get("reason"),
                outcome.get("survivor_issue_id"),
                outcome.get("source_issue_id"),
            )
            if outcome["action"] == "AUTO_MERGE":
                auto_merge_count += 1
                merged_count += 1
                consumed_new_ids.add(new_issue_id)
                refreshed_survivor = list_issues_by_ids(issue_ids=[preexisting_issue_id])
                if refreshed_survivor:
                    issue_by_id[preexisting_issue_id] = refreshed_survivor[0]
                    surviving_preexisting = [
                        refreshed_survivor[0] if int(issue["id"]) == preexisting_issue_id else issue
                        for issue in surviving_preexisting
                    ]
                break

    logger.warning(
        "Issue detection new-preexisting reconciliation finished: job_id=%s preexisting_snapshot_count=%s surviving_preexisting_count=%s new_this_cycle_count=%s candidate_pair_count=%s evaluated_pair_count=%s auto_merge_count=%s merge_candidate_count=%s do_not_merge_count=%s merged_count=%s skipped_count=%s",
        job_id,
        len(normalized_preexisting_ids),
        len(surviving_preexisting),
        len(normalized_new_ids),
        candidate_pair_count,
        evaluated_pair_count,
        auto_merge_count,
        merge_candidate_count,
        do_not_merge_count,
        merged_count,
        skipped_count,
    )
    return merged_count


def _rank_preexisting_issue_candidates(
    new_issue: dict[str, Any],
    preexisting_issues: list[dict[str, Any]],
    *,
    top_k: int,
) -> list[tuple[dict[str, Any], float]]:
    ranked: list[tuple[dict[str, Any], float]] = []
    new_canonical = list(new_issue.get("canonical_embedding") or new_issue.get("centroid_embedding") or [])
    new_centroid = list(new_issue.get("centroid_embedding") or new_canonical)
    for candidate in preexisting_issues:
        if int(candidate["id"]) == int(new_issue["id"]):
            continue
        if candidate.get("primary_topic") != new_issue.get("primary_topic"):
            continue
        candidate_canonical = list(candidate.get("canonical_embedding") or candidate.get("centroid_embedding") or [])
        candidate_centroid = list(candidate.get("centroid_embedding") or candidate_canonical)
        similarity = max(
            _cosine(new_canonical, candidate_canonical),
            _cosine(new_centroid, candidate_centroid),
        )
        if similarity < settings.issue_detection_member_borderline_threshold:
            continue
        ranked.append((candidate, float(similarity)))
    ranked.sort(key=lambda item: item[1], reverse=True)
    return ranked[: max(1, int(top_k))]


def merge_issue_backfill(
    payload: IssueDetectionRunRequest | None = None,
    *,
    llm_client: LlmClient | None = None,
) -> IssueDetectionRunResponse:
    request = payload or IssueDetectionRunRequest()
    logger.warning(
        "Issue merge backfill started: platform=%s lookback_days=%s include_recent_closed=%s top_k=%s",
        request.platform,
        settings.issue_merge_backfill_lookback_days,
        settings.issue_merge_backfill_include_recent_closed,
        settings.issue_merge_backfill_top_k,
    )
    eligible_issues = list_issue_merge_backfill_candidates(
        platform=request.platform,
        assignment_version=settings.issue_detection_assignment_version,
        lookback_days=settings.issue_merge_backfill_lookback_days,
        include_recent_closed=settings.issue_merge_backfill_include_recent_closed,
        limit=max(100, settings.issue_detection_max_clusters_per_run * settings.issue_merge_backfill_top_k * 2),
    )
    eligible_issues = [
        issue
        for issue in eligible_issues
        if str(issue.get("status") or "") not in {"MERGED", "DELETED"}
    ]
    candidate_pairs = _issue_merge_backfill_candidate_pairs(
        eligible_issues,
        top_k=settings.issue_merge_backfill_top_k,
    )
    seen_pairs: set[tuple[int, int]] = set()
    consumed_sources: set[int] = set()
    protected_survivors: set[int] = set()
    evaluated_pairs = 0
    auto_merged = 0
    do_not_merge = 0
    failed = 0
    for left, right in candidate_pairs:
        left_id = int(left["id"])
        right_id = int(right["id"])
        pair_key = tuple(sorted((left_id, right_id)))
        if left_id == right_id or pair_key in seen_pairs:
            continue
        seen_pairs.add(pair_key)
        if left_id in consumed_sources or right_id in consumed_sources:
            continue
        if str(left.get("status") or "") in {"MERGED", "DELETED"}:
            continue
        if str(right.get("status") or "") in {"MERGED", "DELETED"}:
            continue
        try:
            outcome = _evaluate_issue_merge_pair(
                left,
                right,
                llm_client=llm_client,
                auto_merge_reason="auto_merge_by_embedding_and_metadata",
                llm_auto_merge_reason="llm_validated_ambiguous_merge",
                record_final_do_not_merge=True,
                do_not_merge_reason="hard_reject_different_case",
                blocked_source_issue_ids=protected_survivors,
            )
        except Exception:
            failed += 1
            logger.exception(
                "Issue merge backfill pair failed: left_issue_id=%s right_issue_id=%s",
                left_id,
                right_id,
            )
            continue
        if outcome["action"] in {"SKIPPED_HISTORY", "SKIPPED_CHAIN"}:
            continue
        evaluated_pairs += 1
        if outcome["action"] == "AUTO_MERGE":
            consumed_sources.add(int(outcome["source_issue_id"]))
            protected_survivors.add(int(outcome["survivor_issue_id"]))
            auto_merged += 1
        elif outcome["action"] == "DO_NOT_MERGE":
            do_not_merge += 1
        elif outcome["action"] == "MERGE_CANDIDATE":
            failed += 1
    logger.warning(
        "Issue merge backfill finished: platform=%s processed_issues=%s candidate_pairs=%s auto_merged=%s do_not_merge=%s failed=%s",
        request.platform,
        len(eligible_issues),
        evaluated_pairs,
        auto_merged,
        do_not_merge,
        failed,
    )
    return IssueDetectionRunResponse(
        step="merge_issue_backfill",
        processed_issues=len(eligible_issues),
        candidate_pairs=evaluated_pairs,
        auto_merged=auto_merged,
        do_not_merge=do_not_merge,
        failed=failed,
        issues_updated=auto_merged,
    )


def _merge_pair_outcome(
    *,
    action: str,
    left_issue_id: int | None = None,
    right_issue_id: int | None = None,
    survivor_issue_id: int | None = None,
    source_issue_id: int | None = None,
    decision: dict[str, Any] | None = None,
    reason: str | None = None,
) -> dict[str, Any]:
    outcome: dict[str, Any] = {"action": action}
    if left_issue_id is not None:
        outcome["left_issue_id"] = left_issue_id
    if right_issue_id is not None:
        outcome["right_issue_id"] = right_issue_id
    if survivor_issue_id is not None:
        outcome["survivor_issue_id"] = survivor_issue_id
    if source_issue_id is not None:
        outcome["source_issue_id"] = source_issue_id
    if decision is not None:
        outcome.update(
            {
                "merge_score": float(decision.get("merge_score") or 0.0),
                "shared_case_anchors": list(decision.get("shared_case_anchors") or []),
                "conflict_reasons": list(decision.get("conflict_reasons") or []),
                "reason": reason or str(decision.get("reason") or ""),
            }
        )
    elif reason is not None:
        outcome["reason"] = reason
    return outcome


def _evaluate_issue_merge_pair(
    left: dict[str, Any],
    right: dict[str, Any],
    *,
    llm_client: LlmClient | None,
    auto_merge_reason: str,
    llm_auto_merge_reason: str,
    record_final_do_not_merge: bool,
    do_not_merge_reason: str,
    blocked_source_issue_ids: set[int] | None = None,
    preferred_survivor_issue_id: int | None = None,
) -> dict[str, Any]:
    left_id = int(left["id"])
    right_id = int(right["id"])
    if has_do_not_merge_history(left_issue_id=left_id, right_issue_id=right_id):
        logger.warning(
            "Issue detection merge skipped by do-not-merge history: left_issue_id=%s right_issue_id=%s",
            left_id,
            right_id,
        )
        return _merge_pair_outcome(
            action="SKIPPED_HISTORY",
            left_issue_id=left_id,
            right_issue_id=right_id,
            reason="guarded_by_previous_do_not_merge",
        )
    decision = _issue_merge_decision(left, right)
    logger.warning(
        "Issue detection merge candidate scored: left_issue_id=%s right_issue_id=%s merge_score=%.4f canonical_similarity=%.4f centroid_similarity=%.4f score_components=%s shared_case_anchors=%s conflict_reasons=%s decision=%s",
        left_id,
        right_id,
        decision["merge_score"],
        decision["canonical_similarity"],
        decision["centroid_similarity"],
        decision.get("score_components") or {},
        decision["shared_case_anchors"],
        decision["conflict_reasons"],
        decision["decision"],
    )
    if decision["decision"] == "AUTO_MERGE":
        survivor, source = _choose_merge_survivor(left, right)
        if preferred_survivor_issue_id in {left_id, right_id}:
            survivor = left if left_id == preferred_survivor_issue_id else right
            source = right if left_id == preferred_survivor_issue_id else left
        if blocked_source_issue_ids and int(source["id"]) in blocked_source_issue_ids:
            logger.warning(
                "Issue detection merge skipped to avoid inconsistent chain: survivor_issue_id=%s source_issue_id=%s",
                survivor["id"],
                source["id"],
            )
            return _merge_pair_outcome(
                action="SKIPPED_CHAIN",
                survivor_issue_id=int(survivor["id"]),
                source_issue_id=int(source["id"]),
                decision=decision,
                reason="blocked_source_issue_id",
            )
        merge_issues(
            survivor_issue_id=int(survivor["id"]),
            source_issue_id=int(source["id"]),
            assignment_version=settings.issue_detection_assignment_version,
            merge_score=float(decision["merge_score"]),
            shared_case_anchors=list(decision["shared_case_anchors"]),
            conflict_reasons=list(decision["conflict_reasons"]),
            reason=auto_merge_reason,
        )
        return _merge_pair_outcome(
            action="AUTO_MERGE",
            survivor_issue_id=int(survivor["id"]),
            source_issue_id=int(source["id"]),
            decision=decision,
            reason=auto_merge_reason,
        )
    if decision["decision"] == "MERGE_CANDIDATE":
        validated_decision = _validate_ambiguous_merge_with_llm(
            left=left,
            right=right,
            decision=decision,
            llm_client=llm_client,
        )
        if validated_decision == "AUTO_MERGE":
            specific_event_guard_reason = _specific_event_merge_guard_reason(left, right)
            if specific_event_guard_reason:
                record_issue_merge_decision(
                    left_issue_id=left_id,
                    right_issue_id=right_id,
                    decision="DO_NOT_MERGE",
                    merge_score=float(decision["merge_score"]),
                    shared_case_anchors=list(decision["shared_case_anchors"]),
                    conflict_reasons=list(decision["conflict_reasons"]),
                    reason=specific_event_guard_reason,
                )
                return _merge_pair_outcome(
                    action="DO_NOT_MERGE",
                    left_issue_id=left_id,
                    right_issue_id=right_id,
                    decision=decision,
                    reason=specific_event_guard_reason,
                )
            survivor, source = _choose_merge_survivor(left, right)
            if preferred_survivor_issue_id in {left_id, right_id}:
                survivor = left if left_id == preferred_survivor_issue_id else right
                source = right if left_id == preferred_survivor_issue_id else left
            if blocked_source_issue_ids and int(source["id"]) in blocked_source_issue_ids:
                logger.warning(
                    "Issue detection merge skipped to avoid inconsistent chain: survivor_issue_id=%s source_issue_id=%s",
                    survivor["id"],
                    source["id"],
                )
                return _merge_pair_outcome(
                    action="SKIPPED_CHAIN",
                    survivor_issue_id=int(survivor["id"]),
                    source_issue_id=int(source["id"]),
                    decision=decision,
                    reason="blocked_source_issue_id",
                )
            merge_issues(
                survivor_issue_id=int(survivor["id"]),
                source_issue_id=int(source["id"]),
                assignment_version=settings.issue_detection_assignment_version,
                merge_score=float(decision["merge_score"]),
                shared_case_anchors=list(decision["shared_case_anchors"]),
                conflict_reasons=list(decision["conflict_reasons"]),
                reason=llm_auto_merge_reason,
            )
            return _merge_pair_outcome(
                action="AUTO_MERGE",
                survivor_issue_id=int(survivor["id"]),
                source_issue_id=int(source["id"]),
                decision=decision,
                reason=llm_auto_merge_reason,
            )
        record_issue_merge_decision(
            left_issue_id=left_id,
            right_issue_id=right_id,
            decision=validated_decision,
            merge_score=float(decision["merge_score"]),
            shared_case_anchors=list(decision["shared_case_anchors"]),
            conflict_reasons=list(decision["conflict_reasons"]),
            reason="llm_validated_do_not_merge"
            if validated_decision == "DO_NOT_MERGE"
            else "merge_candidate_llm_validation",
        )
        return _merge_pair_outcome(
            action="DO_NOT_MERGE" if validated_decision == "DO_NOT_MERGE" else "MERGE_CANDIDATE",
            left_issue_id=left_id,
            right_issue_id=right_id,
            decision=decision,
            reason="llm_validated_do_not_merge"
            if validated_decision == "DO_NOT_MERGE"
            else "merge_candidate_llm_validation",
        )
    if record_final_do_not_merge:
        record_issue_merge_decision(
            left_issue_id=left_id,
            right_issue_id=right_id,
            decision="DO_NOT_MERGE",
            merge_score=float(decision["merge_score"]),
            shared_case_anchors=list(decision["shared_case_anchors"]),
            conflict_reasons=list(decision["conflict_reasons"]),
            reason=str(decision.get("reason") or do_not_merge_reason),
        )
        return _merge_pair_outcome(
            action="DO_NOT_MERGE",
            left_issue_id=left_id,
            right_issue_id=right_id,
            decision=decision,
            reason=str(decision.get("reason") or do_not_merge_reason),
        )
    return _merge_pair_outcome(
        action="DO_NOT_MERGE",
        left_issue_id=left_id,
        right_issue_id=right_id,
        decision=decision,
        reason=str(decision.get("reason") or do_not_merge_reason),
    )


def _issue_merge_backfill_candidate_pairs(
    issues: list[dict[str, Any]],
    *,
    top_k: int,
) -> list[tuple[dict[str, Any], dict[str, Any]]]:
    pairs: list[tuple[dict[str, Any], dict[str, Any]]] = []
    for topic in sorted({str(issue.get("primary_topic") or "") for issue in issues}):
        topic_issues = [issue for issue in issues if str(issue.get("primary_topic") or "") == topic]
        pairs.extend(_issue_merge_backfill_topic_pairs(topic_issues, top_k=top_k))
    return pairs


def _issue_merge_backfill_topic_pairs(
    issues: list[dict[str, Any]],
    *,
    top_k: int,
) -> list[tuple[dict[str, Any], dict[str, Any]]]:
    indexed_vectors = [
        (index, list(issue.get("canonical_embedding") or issue.get("centroid_embedding") or []))
        for index, issue in enumerate(issues)
        if issue.get("canonical_embedding") or issue.get("centroid_embedding")
    ]
    if len(indexed_vectors) < 2:
        return []
    try:
        import faiss
        import numpy as np
    except ImportError:
        return _issue_merge_backfill_topic_pairs_with_sklearn(issues, indexed_vectors, top_k=top_k)
    matrix = np.array([vector for _, vector in indexed_vectors], dtype="float32")
    if matrix.ndim != 2 or matrix.shape[0] < 2:
        return []
    faiss.normalize_L2(matrix)
    index = faiss.IndexFlatIP(matrix.shape[1])
    index.add(matrix)
    neighbor_count = min(matrix.shape[0], max(2, top_k + 1))
    _scores, neighbors = index.search(matrix, neighbor_count)
    pairs: list[tuple[dict[str, Any], dict[str, Any]]] = []
    seen: set[tuple[int, int]] = set()
    for row_index, neighbor_row in enumerate(neighbors):
        left_issue_index = indexed_vectors[row_index][0]
        for neighbor_index in neighbor_row:
            if int(neighbor_index) < 0 or int(neighbor_index) == row_index:
                continue
            right_issue_index = indexed_vectors[int(neighbor_index)][0]
            pair_key = tuple(sorted((int(issues[left_issue_index]["id"]), int(issues[right_issue_index]["id"]))))
            if pair_key in seen:
                continue
            seen.add(pair_key)
            pairs.append((issues[left_issue_index], issues[right_issue_index]))
    return pairs


def _issue_merge_backfill_topic_pairs_with_sklearn(
    issues: list[dict[str, Any]],
    indexed_vectors: list[tuple[int, list[float]]],
    *,
    top_k: int,
) -> list[tuple[dict[str, Any], dict[str, Any]]]:
    try:
        import numpy as np
        from sklearn.neighbors import NearestNeighbors
    except ImportError as exc:
        raise IssueDetectionError("FAISS atau scikit-learn dibutuhkan untuk merge issue backfill top-K.") from exc
    matrix = np.array([vector for _, vector in indexed_vectors], dtype="float32")
    if matrix.ndim != 2 or matrix.shape[0] < 2:
        return []
    logger.warning("Issue merge backfill FAISS unavailable; using sklearn nearest-neighbor top-k.")
    neighbor_count = min(matrix.shape[0], max(2, top_k + 1))
    nearest = NearestNeighbors(n_neighbors=neighbor_count, metric="cosine")
    nearest.fit(matrix)
    _distances, neighbors = nearest.kneighbors(matrix)
    pairs: list[tuple[dict[str, Any], dict[str, Any]]] = []
    seen: set[tuple[int, int]] = set()
    for row_index, neighbor_row in enumerate(neighbors):
        left_issue_index = indexed_vectors[row_index][0]
        for neighbor_index in neighbor_row:
            if int(neighbor_index) < 0 or int(neighbor_index) == row_index:
                continue
            right_issue_index = indexed_vectors[int(neighbor_index)][0]
            pair_key = tuple(sorted((int(issues[left_issue_index]["id"]), int(issues[right_issue_index]["id"]))))
            if pair_key in seen:
                continue
            seen.add(pair_key)
            pairs.append((issues[left_issue_index], issues[right_issue_index]))
    return pairs


def _validate_ambiguous_merge_with_llm(
    *,
    left: dict[str, Any],
    right: dict[str, Any],
    decision: dict[str, Any],
    llm_client: LlmClient | None,
) -> str:
    try:
        client = llm_client
        if client is None:
            client = LlmClient(_build_issue_detection_llm_config())
    except LlmClientError as exc:
        logger.warning(
            "Issue detection merge LLM skipped: left_issue_id=%s right_issue_id=%s reason=%s",
            left["id"],
            right["id"],
            exc,
        )
        return "MERGE_CANDIDATE"

    prompt = {
        "instruction": (
            "Validate whether these two social-media issues describe the same issue or the same underlying ongoing case. "
            "Use only the issue-level metadata provided; no member content is included. "
            "Internally classify the relationship as SAME_ISSUE, SAME_CASE_UPDATE, SAME_EVENT_SERIES, RELATED_CONTEXT, DIFFERENT_ISSUE, or UNKNOWN. "
            "Return MERGE only for SAME_ISSUE or SAME_CASE_UPDATE. "
            "Return DO_NOT_MERGE for SAME_EVENT_SERIES, RELATED_CONTEXT, DIFFERENT_ISSUE, or UNKNOWN. "
            "Same broader context, same ceremony series, same institution, overlapping participants, same location, or nearby dates do not by themselves mean the same issue. "
            "For SPECIFIC_EVENT, merge only when both issues refer to the same concrete event. "
            "If the primary action/event is different, return DO_NOT_MERGE even if both events belong to the same broader event series. "
            "Examples of different primary actions: pengukuhan != kirab, sidang != upacara, pelantikan != penggeledahan, penangkapan != konferensi pers, peluncuran != seremoni lain. "
            "For ONGOING_CASE, different updates, stages, consequences, or response actions may still belong to the same underlying case when case anchors are compatible. "
            "For EVENT_SERIES, do not merge a series with a separate specific event only because the event is part of the series. "
            "Return minified JSON only, exactly like {\"relationship\":\"SAME_CASE_UPDATE\",\"decision\":\"MERGE\",\"confidence\":0.97} "
            "or {\"relationship\":\"DIFFERENT_ISSUE\",\"decision\":\"DO_NOT_MERGE\",\"confidence\":0.99}. "
            "Allowed relationship values are SAME_ISSUE, SAME_CASE_UPDATE, SAME_EVENT_SERIES, RELATED_CONTEXT, DIFFERENT_ISSUE, and UNKNOWN. "
            "Do not include reasoning or extra keys."
        ),
        "left_issue": _merge_llm_issue_payload(left),
        "right_issue": _merge_llm_issue_payload(right),
        "allowed_decisions": ["MERGE", "DO_NOT_MERGE"],
        "merge_relationships": ["SAME_ISSUE", "SAME_CASE_UPDATE"],
        "do_not_merge_relationships": ["SAME_EVENT_SERIES", "RELATED_CONTEXT", "DIFFERENT_ISSUE", "UNKNOWN"],
    }
    attempts = [
        {"attempt_mode": "normal", "max_tokens": _issue_detection_llm_normal_max_tokens()},
    ]
    recovery_used = False
    normal_retry_used = False
    attempt_index = 0
    parsed: dict[str, Any] | None = None
    while attempt_index < len(attempts):
        attempt = attempts[attempt_index]
        attempt_index += 1
        provider_options = _issue_detection_provider_options()
        response_format = {"type": "json_object"}
        logger.warning(
            "Issue detection LLM request options: task_type=merge_validation left_issue_id=%s right_issue_id=%s attempt=%s attempt_mode=%s provider=%s model=%s max_tokens=%s reasoning_enabled=%s reasoning_disable_mode=%s provider_options=%s response_format=%s",
            left["id"],
            right["id"],
            attempt_index,
            attempt["attempt_mode"],
            getattr(getattr(client, "config", None), "provider", None),
            getattr(getattr(client, "config", None), "model", None),
            attempt["max_tokens"],
            settings.issue_detection_reasoning_enabled,
            settings.issue_detection_reasoning_disable_mode,
            provider_options,
            response_format,
        )
        try:
            result = client.chat_completion(
                [
                    ChatMessage(role="system", content="You are a concise news issue merge validator."),
                    ChatMessage(role="user", content=json.dumps(prompt, default=str, ensure_ascii=False)),
                ],
                max_tokens=int(attempt["max_tokens"]),
                temperature=0.0,
                response_format=response_format,
                provider_options=provider_options,
            )
            token_counts = _extract_token_counts(result.raw)
            finish_reason = _extract_finish_reason(result.raw)
            reasoning_tokens = _extract_reasoning_tokens(result.raw)
            content_is_empty = not bool((result.content or "").strip())
            logger.warning(
                "Issue detection LLM response: task_type=merge_validation left_issue_id=%s right_issue_id=%s attempt=%s attempt_mode=%s provider=%s model=%s max_tokens=%s prompt_tokens=%s completion_tokens=%s reasoning_tokens=%s finish_reason=%s content_empty=%s reasoning_only=%s error_kind=%s will_retry=%s next_retry_strategy=%s raw=%r",
                left["id"],
                right["id"],
                attempt_index,
                attempt["attempt_mode"],
                getattr(getattr(client, "config", None), "provider", None),
                getattr(getattr(client, "config", None), "model", None),
                attempt["max_tokens"],
                token_counts["input_token_count"],
                token_counts["output_token_count"],
                reasoning_tokens,
                finish_reason,
                content_is_empty,
                False,
                None,
                False,
                None,
                _truncate_raw_content(result.content),
            )
            if finish_reason == "length":
                raise LlmClientError(
                    "LLM merge validator returned length response.",
                    finish_reason=finish_reason,
                    content=result.content,
                    content_is_empty=content_is_empty,
                    reasoning_only=False,
                    token_counts=token_counts,
                )
            parsed = json.loads(result.content)
            break
        except (LlmClientError, json.JSONDecodeError, TypeError) as exc:
            error_kind = _merge_llm_error_kind(exc)
            should_retry = False
            next_retry_strategy: str | None = None
            if _should_use_issue_detection_budget_recovery(
                error_kind,
                attempt_mode=str(attempt["attempt_mode"]),
                recovery_used=recovery_used,
            ):
                recovery_used = True
                attempts = attempts[:attempt_index] + [
                    {
                        "attempt_mode": "budget_recovery",
                        "max_tokens": _issue_detection_llm_recovery_max_tokens(),
                    }
                ]
                should_retry = True
                next_retry_strategy = "larger_output_budget"
            elif (
                not normal_retry_used
                and str(attempt["attempt_mode"]) == "normal"
                and error_kind in {"provider_timeout", "provider_transient_error"}
            ):
                normal_retry_used = True
                attempts = attempts[:attempt_index] + [
                    {"attempt_mode": "normal", "max_tokens": _issue_detection_llm_normal_max_tokens()}
                ]
                should_retry = True
                next_retry_strategy = "normal_retry"
            logged_error_kind = _issue_detection_terminal_error_kind(
                error_kind,
                attempt_mode=str(attempt["attempt_mode"]),
            )
            token_counts = _llm_error_token_counts(exc)
            logger.warning(
                "Issue detection LLM attempt failed: task_type=merge_validation left_issue_id=%s right_issue_id=%s attempt=%s attempt_mode=%s provider=%s model=%s max_tokens=%s prompt_tokens=%s completion_tokens=%s finish_reason=%s content_empty=%s reasoning_only=%s error_kind=%s will_retry=%s next_retry_strategy=%s error=%s raw=%r",
                left["id"],
                right["id"],
                attempt_index,
                attempt["attempt_mode"],
                getattr(getattr(client, "config", None), "provider", None),
                getattr(getattr(client, "config", None), "model", None),
                attempt["max_tokens"],
                token_counts["input_token_count"],
                token_counts["output_token_count"],
                getattr(exc, "finish_reason", None),
                bool(getattr(exc, "content_is_empty", False)),
                bool(getattr(exc, "reasoning_only", False)),
                logged_error_kind,
                should_retry,
                next_retry_strategy,
                exc,
                _truncate_raw_content(getattr(exc, "content", None)),
                exc_info=not should_retry and logged_error_kind not in _KNOWN_LLM_ATTEMPT_ERROR_KINDS,
            )
            if not should_retry:
                return "MERGE_CANDIDATE"
            time.sleep(0.25 * (2 ** (attempt_index - 1)))
    if parsed is None:
        return "MERGE_CANDIDATE"
    relationship = str(parsed.get("relationship") or "").strip().upper()
    raw_decision = str(parsed.get("decision") or "").strip().upper()
    merge_relationships = {"SAME_ISSUE", "SAME_CASE_UPDATE"}
    do_not_merge_relationships = {"SAME_EVENT_SERIES", "RELATED_CONTEXT", "DIFFERENT_ISSUE", "UNKNOWN"}
    if relationship not in merge_relationships | do_not_merge_relationships:
        return "MERGE_CANDIDATE"
    if raw_decision == "MERGE" and relationship in merge_relationships:
        validated = "AUTO_MERGE"
    elif raw_decision == "DO_NOT_MERGE" and relationship in do_not_merge_relationships:
        validated = "DO_NOT_MERGE"
    else:
        return "MERGE_CANDIDATE"
    logger.warning(
        "Issue detection merge LLM decision: left_issue_id=%s right_issue_id=%s relationship=%s decision=%s confidence=%s",
        left["id"],
        right["id"],
        relationship,
        validated,
        parsed.get("confidence"),
    )
    return validated


def _merge_llm_issue_payload(issue: dict[str, Any]) -> dict[str, Any]:
    return {
        "name": issue.get("issue_name"),
        "issue_scope": issue.get("issue_scope"),
        "canonical_event_summary": issue.get("canonical_event_summary"),
        "event_type": issue.get("event_type"),
        "main_entity": issue.get("main_entity"),
        "related_entities": issue.get("related_entities") or [],
        "location": issue.get("location"),
        "primary_location": issue.get("primary_location"),
        "locations": issue.get("locations") or [],
        "event_date": issue.get("event_date"),
        "event_start_date": issue.get("event_start_date"),
        "event_end_date": issue.get("event_end_date"),
    }


def _issue_merge_decision(left: dict[str, Any], right: dict[str, Any]) -> dict[str, Any]:
    if left.get("primary_topic") != right.get("primary_topic"):
        return _merge_decision_payload(left, right, decision="DO_NOT_MERGE", reason="topic_mismatch")
    left_facts = _issue_facts(left)
    right_facts = _issue_facts(right)
    subtopic_mismatch = not _subtopic_compatible(left.get("subtopic"), right.get("subtopic"))
    consistency = _check_event_consistency(left_facts, right_facts)
    conflict_reasons = list(consistency["reasons"])
    raw_shared_case_anchors = _shared_case_anchors(left_facts, right_facts)
    temporal_relation = _specific_event_temporal_relation(left, right)
    if temporal_relation != "NOT_APPLICABLE" and temporal_relation != "STRONG":
        raw_shared_case_anchors = [anchor for anchor in raw_shared_case_anchors if anchor != "event_date"]
        if temporal_relation == "SEPARATED":
            conflict_reasons.append("specific_event_temporal_mismatch")
    same_parent_event = _same_parent_event_compatible(
        left_facts,
        right_facts,
        raw_shared_case_anchors,
        conflict_reasons,
    )
    canonical_similarity = _cosine(
        list(left.get("canonical_embedding") or left["centroid_embedding"]),
        list(right.get("canonical_embedding") or right["centroid_embedding"]),
    )
    centroid_similarity = _cosine(list(left["centroid_embedding"]), list(right["centroid_embedding"]))
    if subtopic_mismatch:
        conflict_reasons.append("subtopic_mismatch_penalty")
    shared_case_anchors = _sanitize_shared_case_anchors(
        raw_shared_case_anchors,
        _compatibility_conflicts(
            conflict_reasons,
            parent_event_compatible=same_parent_event,
        ),
    )
    blocking_conflicts = _issue_merge_blocking_conflicts(
        left=left,
        right=right,
        shared_case_anchors=shared_case_anchors,
        conflict_reasons=conflict_reasons,
        canonical_similarity=canonical_similarity,
        centroid_similarity=centroid_similarity,
        parent_event_compatible=same_parent_event,
    )
    merge_score, score_components = _merge_score_components(
        left=left,
        right=right,
        left_facts=left_facts,
        right_facts=right_facts,
        canonical_similarity=canonical_similarity,
        centroid_similarity=centroid_similarity,
        shared_case_anchors=shared_case_anchors,
        conflict_reasons=conflict_reasons,
        parent_event_compatible=same_parent_event,
    )
    case_anchor_compatible = _case_anchor_compatible(
        shared_case_anchors,
        blocking_conflicts,
        allow_context_only=False,
        parent_event_compatible=same_parent_event,
    )
    auto_action_conflicts = _compatibility_conflicts(
        conflict_reasons,
        parent_event_compatible=same_parent_event,
    )
    auto_requires_llm_validation = (
        _has_auto_action_conflict(auto_action_conflicts)
        or _is_event_series_specific_event_pair(left, right)
        or bool(_specific_event_merge_guard_reason(left, right))
    )
    if (
        consistency["status"] == "INCONSISTENT"
        or temporal_relation == "SEPARATED"
        or _has_hard_case_conflict(blocking_conflicts)
    ):
        decision = "DO_NOT_MERGE"
        reason = "hard_reject_different_case"
    elif (
        merge_score >= settings.issue_detection_existing_issue_threshold
        and canonical_similarity >= settings.issue_detection_member_borderline_threshold
        and centroid_similarity >= settings.issue_detection_member_borderline_threshold
        and case_anchor_compatible
    ):
        decision = "MERGE_CANDIDATE" if auto_requires_llm_validation else "AUTO_MERGE"
        reason = "merge_candidate_llm_validation" if decision == "MERGE_CANDIDATE" else "auto_merge_by_embedding_and_metadata"
    elif (
        merge_score >= settings.issue_detection_member_borderline_threshold
        and shared_case_anchors
        and case_anchor_compatible
        and not _has_hard_case_conflict(blocking_conflicts)
    ):
        decision = "MERGE_CANDIDATE"
        reason = "merge_candidate_llm_validation"
    else:
        decision = "DO_NOT_MERGE"
        reason = "insufficient_case_anchor" if not case_anchor_compatible else "below_merge_threshold"
    return {
        "decision": decision,
        "merge_score": float(merge_score),
        "canonical_similarity": float(canonical_similarity),
        "centroid_similarity": float(centroid_similarity),
        "shared_case_anchors": shared_case_anchors,
        "conflict_reasons": conflict_reasons,
        "case_anchor_compatible": case_anchor_compatible,
        "same_parent_event": same_parent_event,
        "score_components": score_components,
        "reason": reason,
    }


def _merge_decision_payload(left: dict[str, Any], right: dict[str, Any], *, decision: str, reason: str) -> dict[str, Any]:
    return {
        "decision": decision,
        "merge_score": 0.0,
        "canonical_similarity": 0.0,
        "centroid_similarity": 0.0,
        "shared_case_anchors": [],
        "conflict_reasons": [reason],
        "case_anchor_compatible": False,
        "same_parent_event": False,
        "score_components": {},
        "reason": reason,
    }


def _choose_merge_survivor(left: dict[str, Any], right: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
    left_count = int(left.get("member_count") or left.get("content_count") or 0)
    right_count = int(right.get("member_count") or right.get("content_count") or 0)
    if left_count > right_count:
        return left, right
    if right_count > left_count:
        return right, left
    return (left, right) if int(left["id"]) < int(right["id"]) else (right, left)


def _encode_texts(texts: list[str]) -> list[list[float]]:
    try:
        return encode_embedding_texts(
            texts,
            model_name=settings.issue_detection_embedding_model,
            batch_size=settings.issue_detection_embedding_batch_size,
            log_prefix="Issue detection embedding",
        )
    except EmbeddingServiceError as exc:
        raise IssueDetectionError(str(exc)) from exc


def _build_issue_cluster_view(contents: list[dict[str, Any]]) -> dict[str, Any] | None:
    if not contents:
        return None
    embeddings = [list(map(float, item["embedding"])) for item in contents if item.get("embedding")]
    if not embeddings:
        return None
    projected_points, centroid = _project_embeddings_2d(embeddings)
    points = []
    for item, (x, y) in zip(contents, projected_points, strict=True):
        points.append(
            {
                "content_id": int(item["content_id"]),
                "x": float(x),
                "y": float(y),
                "issue_assignment_status": item["issue_assignment_status"],
                "similarity": item.get("similarity"),
                "similarity_source": item.get("similarity_source"),
                "event_consistency_status": item.get("event_consistency_status"),
                "cluster_probability": item.get("cluster_probability"),
                "cluster_outlier_score": item.get("cluster_outlier_score"),
                "author_username": item.get("author_username"),
                "caption": item.get("caption"),
            }
        )
    return {
        "method": "pca",
        "centroid_x": float(centroid[0]),
        "centroid_y": float(centroid[1]),
        "points": points,
    }


def _build_issue_cluster_diagnostics(contents: list[dict[str, Any]]) -> dict[str, Any] | None:
    if not contents:
        return None
    similarities = [float(item["similarity"]) for item in contents if item.get("similarity") is not None]
    probabilities = [
        float(item["cluster_probability"])
        for item in contents
        if item.get("cluster_probability") is not None
    ]
    outliers = [
        float(item["cluster_outlier_score"])
        for item in contents
        if item.get("cluster_outlier_score") is not None
    ]
    consistency_counts: dict[str, int] = {}
    similarity_source_counts: dict[str, int] = {}
    status_counts = {"ASSIGNED": 0, "LOW_CONFIDENCE": 0, "PENDING": 0, "FAILED": 0}
    for item in contents:
        status = str(item.get("issue_assignment_status") or "PENDING")
        status_counts[status] = status_counts.get(status, 0) + 1
        consistency = str(item.get("event_consistency_status") or "UNKNOWN")
        consistency_counts[consistency] = consistency_counts.get(consistency, 0) + 1
        source = str(item.get("similarity_source") or "UNKNOWN")
        similarity_source_counts[source] = similarity_source_counts.get(source, 0) + 1
    ordered = sorted(similarities)
    p10_index = max(0, math.ceil(0.1 * len(ordered)) - 1) if ordered else 0
    return {
        "assigned_count": status_counts.get("ASSIGNED", 0),
        "low_confidence_count": status_counts.get("LOW_CONFIDENCE", 0),
        "pending_count": status_counts.get("PENDING", 0),
        "failed_count": status_counts.get("FAILED", 0),
        "mean_similarity": (sum(ordered) / len(ordered)) if ordered else None,
        "min_similarity": ordered[0] if ordered else None,
        "p10_similarity": ordered[p10_index] if ordered else None,
        "max_similarity": ordered[-1] if ordered else None,
        "mean_cluster_probability": (sum(probabilities) / len(probabilities)) if probabilities else None,
        "max_cluster_outlier_score": max(outliers) if outliers else None,
        "consistency_counts": consistency_counts,
        "similarity_source_counts": similarity_source_counts,
    }


def _build_pending_cluster_overall_view(contents: list[dict[str, Any]]) -> dict[str, Any] | None:
    if not contents:
        return None
    embeddings = [list(map(float, item["embedding"])) for item in contents if item.get("embedding")]
    if not embeddings:
        return None
    projected_points, centroid = _project_embeddings_2d(embeddings)
    points = []
    for item, (x, y) in zip(contents, projected_points, strict=True):
        points.append(
            {
                "content_id": int(item["content_id"]),
                "x": float(x),
                "y": float(y),
                "issue_assignment_status": item.get("cluster_id") or item["issue_assignment_status"],
                "similarity": item.get("similarity"),
                "similarity_source": item.get("similarity_source"),
                "event_consistency_status": item.get("event_consistency_status"),
                "cluster_probability": item.get("cluster_probability"),
                "cluster_outlier_score": item.get("cluster_outlier_score"),
                "author_username": item.get("author_username"),
                "caption": item.get("caption"),
            }
        )
    return {
        "method": "pca",
        "centroid_x": float(centroid[0]),
        "centroid_y": float(centroid[1]),
        "points": points,
    }


def _mean_or_none(values: list[Any]) -> float | None:
    numeric = [float(value) for value in values if value is not None]
    if not numeric:
        return None
    return sum(numeric) / len(numeric)


def _max_or_none(values: list[Any]) -> float | None:
    numeric = [float(value) for value in values if value is not None]
    if not numeric:
        return None
    return max(numeric)


def _project_embeddings_2d(embeddings: list[list[float]]) -> tuple[list[tuple[float, float]], tuple[float, float]]:
    if not embeddings:
        return [], (0.0, 0.0)
    try:
        import numpy as np
    except ImportError:
        return _project_embeddings_2d_fallback(embeddings)

    matrix = np.array(embeddings, dtype="float64")
    if matrix.shape[0] == 1:
        return [(0.0, 0.0)], (0.0, 0.0)
    centered = matrix - matrix.mean(axis=0, keepdims=True)
    _, _, vh = np.linalg.svd(centered, full_matrices=False)
    components = vh[:2]
    if components.shape[0] == 1:
        components = np.vstack([components, np.zeros_like(components[0])])
    projected = centered @ components.T
    points = [(float(row[0]), float(row[1])) for row in projected]
    centroid = projected.mean(axis=0)
    return points, (float(centroid[0]), float(centroid[1]))


def _project_embeddings_2d_fallback(embeddings: list[list[float]]) -> tuple[list[tuple[float, float]], tuple[float, float]]:
    points = []
    for embedding in embeddings:
        x = float(embedding[0]) if len(embedding) >= 1 else 0.0
        y = float(embedding[1]) if len(embedding) >= 2 else 0.0
        points.append((x, y))
    centroid_x = sum(point[0] for point in points) / len(points)
    centroid_y = sum(point[1] for point in points) / len(points)
    return points, (centroid_x, centroid_y)


def _best_issue_match(
    content: dict[str, Any],
    issues: list[dict[str, Any]],
    *,
    topic: str,
) -> dict[str, Any] | None:
    if not issues:
        return None
    _write_faiss_index(
        name=f"issues-{_safe_index_name(topic)}",
        vectors=[list(map(float, item["centroid_embedding"])) for item in issues],
        ids=[int(item["id"]) for item in issues],
    )
    candidate_facts = _extract_event_facts(
        caption=str(content.get("caption_clean") or ""),
        published_at=content.get("published_at"),
        main_event=content.get("main_event"),
        main_entity=content.get("main_entity"),
        location=content.get("location"),
        event_date=content.get("event_date"),
    )
    best_match: dict[str, Any] | None = None
    for issue in issues:
        subtopic_mismatch = not _subtopic_compatible(content.get("subtopic"), issue.get("subtopic"))
        candidate_match = _score_issue_candidate(
            query_embedding=list(content["embedding"]),
            query_facts=candidate_facts,
            issue=issue,
            subtopic_mismatch=subtopic_mismatch,
        )
        logger.warning(
            "Issue detection existing issue candidate scored: content_id=%s issue_id=%s canonical_similarity=%.4f centroid_similarity=%.4f similarity=%.4f shared_case_anchors=%s conflict_reasons=%s relation_type=%s decision=%s subtopic_mismatch=%s",
            int(content["id"]),
            candidate_match["issue_id"],
            candidate_match["canonical_similarity"],
            candidate_match["centroid_similarity"],
            candidate_match["similarity"],
            candidate_match["shared_case_anchors"],
            candidate_match["event_consistency_reasons"],
            candidate_match["relation_type"],
            "MATCH" if candidate_match["event_consistency_status"] != "INCONSISTENT" else "CONFLICT",
            subtopic_mismatch,
        )
        if (
            best_match is None
            or float(candidate_match["similarity"]) > float(best_match["similarity"])
        ):
            best_match = candidate_match
    return best_match


def _is_existing_issue_match_assignable(match: dict[str, Any] | None) -> bool:
    if match is None:
        return False
    if bool(match.get("reopen_candidate")):
        return _is_closed_issue_reopen_match(match)
    issue_level_decision = match.get("issue_level_decision")
    if issue_level_decision is not None and str(issue_level_decision) not in _ISSUE_REUSE_ALLOWED_DECISIONS:
        return False
    if not bool(match.get("case_anchor_compatible")):
        return False
    conflict_reasons = list(match.get("event_consistency_reasons") or [])
    blocking_conflicts = _compatibility_conflicts(
        conflict_reasons,
        parent_event_compatible=bool(match.get("same_parent_event")),
    )
    if _has_hard_case_conflict(blocking_conflicts):
        return False
    similarity = float(match.get("similarity") or 0.0)
    relation_type = str(match.get("relation_type") or "")
    if relation_type == "CORE_EVENT":
        return similarity >= settings.issue_detection_existing_issue_threshold
    if relation_type == "RELATED_UPDATE":
        threshold = (
            settings.issue_detection_member_borderline_threshold
            if bool(match.get("same_parent_event"))
            else settings.issue_detection_assignment_threshold
        )
        return (
            similarity >= threshold
            and bool(match.get("shared_case_anchors"))
        )
    return False


def _is_closed_issue_reopen_match(match: dict[str, Any] | None) -> bool:
    if match is None:
        return False
    merge_score = float(match.get("merge_score") or 0.0)
    reopen_threshold = min(0.99, settings.issue_detection_existing_issue_threshold + _REOPEN_THRESHOLD_MARGIN)
    if merge_score < reopen_threshold:
        return False
    conflict_reasons = list(match.get("event_consistency_reasons") or [])
    blocking_conflicts = _compatibility_conflicts(
        conflict_reasons,
        parent_event_compatible=False,
    )
    if set(blocking_conflicts) & _REOPEN_HARD_CONFLICTS:
        return False
    anchors = set(match.get("shared_case_anchors") or [])
    if not anchors & _REOPEN_STRONG_CASE_ANCHORS:
        return False
    return _case_anchor_compatible(
        anchors,
        blocking_conflicts,
        allow_context_only=False,
        parent_event_compatible=False,
    )


def _score_issue_candidate(
    *,
    query_embedding: list[float],
    query_facts: dict[str, Any],
    issue: dict[str, Any],
    subtopic_mismatch: bool = False,
) -> dict[str, Any]:
    canonical_similarity = _cosine(query_embedding, list(issue.get("canonical_embedding") or issue["centroid_embedding"]))
    centroid_similarity = _cosine(query_embedding, list(issue["centroid_embedding"]))
    issue_facts = _issue_facts(issue)
    consistency = _check_event_consistency(query_facts, issue_facts)
    conflict_reasons = list(consistency["reasons"])
    raw_shared_case_anchors = _shared_case_anchors(query_facts, issue_facts)
    same_parent_event = _same_parent_event_compatible(
        query_facts,
        issue_facts,
        raw_shared_case_anchors,
        conflict_reasons,
    )
    shared_case_anchors = _sanitize_shared_case_anchors(
        raw_shared_case_anchors,
        _compatibility_conflicts(
            conflict_reasons,
            parent_event_compatible=same_parent_event,
        ),
    )
    case_anchor_compatible = _case_anchor_compatible(
        shared_case_anchors,
        conflict_reasons,
        allow_context_only=True,
        parent_event_compatible=same_parent_event,
    )
    similarity = max(canonical_similarity, centroid_similarity)
    if consistency["status"] == "INCONSISTENT" or not case_anchor_compatible:
        similarity = min(similarity, settings.issue_detection_member_borderline_threshold - 0.01)
    elif shared_case_anchors:
        similarity = min(1.0, similarity + 0.02)
    if subtopic_mismatch:
        similarity = max(0.0, similarity - 0.01)
    query_main_entity = _normalize_fact_text(query_facts.get("main_entity"))
    issue_main_entity = _normalize_fact_text(issue_facts.get("main_entity"))
    has_main_entity_shift = bool(
        query_main_entity
        and issue_main_entity
        and not _facts_similar(query_main_entity, issue_main_entity)
        and "entity" in shared_case_anchors
    )
    has_update_level_difference = same_parent_event and bool(
        set(conflict_reasons) & _PARENT_EVENT_UPDATE_CONFLICTS
    )
    has_update_level_difference = has_update_level_difference or has_main_entity_shift
    relation_type = (
        "CORE_EVENT"
        if (
            similarity >= settings.issue_detection_assignment_threshold
            and consistency["status"] in {"CONSISTENT", "UNKNOWN"}
            and case_anchor_compatible
            and not has_update_level_difference
        )
        else "RELATED_UPDATE"
        if (
            similarity >= settings.issue_detection_member_borderline_threshold
            and shared_case_anchors
            and case_anchor_compatible
        )
        else "LOW_CONFIDENCE"
    )
    assignment_reason = (
        "existing_issue_canonical_or_centroid_match"
        if case_anchor_compatible
        else "case_anchor_incompatible"
    )
    return {
        "issue_id": int(issue["id"]),
        "similarity": float(similarity),
        "canonical_similarity": float(canonical_similarity),
        "centroid_similarity": float(centroid_similarity),
        "event_consistency_status": consistency["status"],
        "event_consistency_reasons": conflict_reasons,
        "shared_case_anchors": shared_case_anchors,
        "case_anchor_compatible": case_anchor_compatible,
        "same_parent_event": same_parent_event,
        "relation_type": relation_type,
        "assignment_reason": assignment_reason,
    }


def _cluster_same_event_reuse_decision(
    *,
    candidate_issue: dict[str, Any],
    existing_issue: dict[str, Any],
    candidate_match: dict[str, Any],
    source_type: str,
) -> dict[str, Any]:
    left_facts = _issue_facts(candidate_issue)
    right_facts = _issue_facts(existing_issue)
    conflict_reasons = list(candidate_match.get("event_consistency_reasons") or [])
    anchors = set(candidate_match.get("shared_case_anchors") or [])
    same_parent_event = bool(candidate_match.get("same_parent_event"))
    temporal_relation = _specific_event_temporal_relation(candidate_issue, existing_issue)
    if temporal_relation != "NOT_APPLICABLE" and temporal_relation != "STRONG":
        anchors.discard("event_date")
        if temporal_relation == "SEPARATED" and "specific_event_temporal_mismatch" not in conflict_reasons:
            conflict_reasons.append("specific_event_temporal_mismatch")
        same_parent_event = _same_parent_event_compatible(
            left_facts,
            right_facts,
            anchors,
            conflict_reasons,
        )
    blocking_conflicts = _compatibility_conflicts(
        conflict_reasons,
        parent_event_compatible=same_parent_event,
    )
    semantic_similarity = float(candidate_match.get("similarity") or 0.0)
    threshold = settings.issue_detection_existing_issue_threshold
    if source_type == "MICRO_CLUSTER":
        threshold = min(0.95, settings.issue_detection_existing_issue_threshold + 0.03)
    has_strong_anchor = _has_sufficient_same_event_anchor(
        left_facts=left_facts,
        right_facts=right_facts,
        shared_case_anchors=anchors,
        same_parent_event=same_parent_event,
        micro_cluster=source_type == "MICRO_CLUSTER",
    )
    localized_location_conflict = _has_localized_location_conflict(
        left_facts=left_facts,
        right_facts=right_facts,
        conflict_reasons=blocking_conflicts,
    )
    topic_conflict = _has_strong_topic_conflict(candidate_issue, existing_issue, anchors)
    specific_event_guard = _specific_event_merge_guard_reason(candidate_issue, existing_issue) is not None
    hard_conflict = (
        str(candidate_match.get("event_consistency_status") or "") == "INCONSISTENT"
        or _has_hard_case_conflict(blocking_conflicts)
        or localized_location_conflict
        or topic_conflict
        or specific_event_guard
    )
    if hard_conflict:
        decision = "DIFFERENT_ISSUE"
    elif semantic_similarity >= threshold and has_strong_anchor:
        decision = "SAME_CASE_UPDATE" if same_parent_event or _is_case_update_scope_pair(candidate_issue, existing_issue) else "SAME_ISSUE"
    elif anchors:
        decision = "RELATED_CONTEXT"
    else:
        decision = "UNKNOWN"
    return {
        "issue_level_decision": decision,
        "issue_reuse_allowed": decision in _ISSUE_REUSE_ALLOWED_DECISIONS,
        "issue_level_merge_decision": decision,
        "issue_level_merge_score": semantic_similarity,
        "same_event_anchor_sufficient": has_strong_anchor,
        "localized_location_conflict": localized_location_conflict,
        "topic_conflict": topic_conflict,
        "shared_case_anchors": list(anchors),
        "event_consistency_reasons": conflict_reasons,
        "same_parent_event": same_parent_event,
    }


def _has_sufficient_same_event_anchor(
    *,
    left_facts: dict[str, Any],
    right_facts: dict[str, Any],
    shared_case_anchors: set[str],
    same_parent_event: bool,
    micro_cluster: bool,
) -> bool:
    if same_parent_event:
        return True
    if "identifying_detail" in shared_case_anchors:
        return True
    if "location" in shared_case_anchors and (
        "event_type" in shared_case_anchors
        or "event_context" in shared_case_anchors
        or "event_date" in shared_case_anchors
    ):
        return True
    if "entity" in shared_case_anchors and (
        "event_type" in shared_case_anchors
        or "event_context" in shared_case_anchors
        or (not micro_cluster and "event_date" in shared_case_anchors)
    ):
        return True
    if not _facts_have_geographic_identity(left_facts, right_facts):
        return "event_type" in shared_case_anchors and "event_context" in shared_case_anchors
    return False


def _facts_have_geographic_identity(left_facts: dict[str, Any], right_facts: dict[str, Any]) -> bool:
    return bool(
        _fact_values(left_facts, "location", "locations")
        or _fact_values(right_facts, "location", "locations")
    )


def _has_localized_location_conflict(
    *,
    left_facts: dict[str, Any],
    right_facts: dict[str, Any],
    conflict_reasons: list[str],
) -> bool:
    if "location_mismatch" not in set(conflict_reasons):
        return False
    return _is_localized_event_facts(left_facts) or _is_localized_event_facts(right_facts)


def _is_localized_event_facts(facts: dict[str, Any]) -> bool:
    if not _fact_values(facts, "location", "locations"):
        return False
    localized_terms = {
        "banjir",
        "flood",
        "kebakaran",
        "fire",
        "gempa",
        "earthquake",
        "longsor",
        "landslide",
        "kecelakaan",
        "accident",
        "ledakan",
        "explosion",
        "evakuasi",
        "tsunami",
    }
    tokens = set(facts.get("event_tokens") or []) | set(_fact_tokens(facts.get("event_type")))
    return bool(tokens & localized_terms)


def _has_strong_topic_conflict(
    candidate_issue: dict[str, Any],
    existing_issue: dict[str, Any],
    shared_case_anchors: set[str],
) -> bool:
    if candidate_issue.get("primary_topic") == existing_issue.get("primary_topic"):
        return False
    return not bool(shared_case_anchors & {"entity", "location", "event_context", "event_type", "identifying_detail"})


def _is_case_update_scope_pair(left: dict[str, Any], right: dict[str, Any]) -> bool:
    return bool(_issue_scope_pair(left, right) & _CASE_UPDATE_SCOPES)


def _candidate_issue_payload(
    *,
    cluster: IssueCluster,
    issue_metadata: dict[str, Any],
    representation_embedding: list[float],
) -> dict[str, Any]:
    location = issue_metadata.get("location")
    main_entity = issue_metadata.get("main_entity")
    event_date = issue_metadata.get("event_date")
    related_entities = list(issue_metadata.get("related_entities") or [])
    if main_entity and main_entity not in related_entities:
        related_entities.append(main_entity)
    locations = list(issue_metadata.get("locations") or [])
    if location and location not in locations:
        locations.append(location)
    return {
        "id": int(issue_metadata.get("id") or 0),
        "centroid_embedding": representation_embedding,
        "canonical_embedding": representation_embedding,
        "content_count": max(1, len(cluster.members)),
        "member_count": max(1, len(cluster.members)),
        "issue_name": issue_metadata.get("issue_name"),
        "issue_scope": issue_metadata.get("issue_scope"),
        "primary_topic": cluster.primary_topic,
        "subtopic": cluster.subtopic,
        "event_type": issue_metadata.get("event_type"),
        "main_entity": main_entity,
        "related_entities": related_entities,
        "location": location,
        "primary_location": location,
        "locations": locations,
        "event_date": event_date,
        "event_start_date": event_date,
        "event_end_date": event_date,
        "canonical_event_summary": issue_metadata.get("canonical_event_summary"),
    }


def _issue_level_reuse_decision(candidate_issue: dict[str, Any], existing_issue: dict[str, Any]) -> dict[str, Any]:
    merge_decision = _issue_merge_decision(candidate_issue, existing_issue)
    left_facts = _issue_facts(candidate_issue)
    right_facts = _issue_facts(existing_issue)
    anchors = set(merge_decision.get("shared_case_anchors") or [])
    conflict_reasons = list(merge_decision.get("conflict_reasons") or [])
    same_parent_event = bool(merge_decision.get("same_parent_event"))
    blocking_conflicts = _compatibility_conflicts(
        conflict_reasons,
        parent_event_compatible=same_parent_event,
    )
    semantic_similarity = max(
        float(merge_decision.get("canonical_similarity") or 0.0),
        float(merge_decision.get("centroid_similarity") or 0.0),
    )
    merge_score = float(merge_decision.get("merge_score") or 0.0)
    left_event_type_tokens = _event_type_token_set(left_facts.get("event_type"))
    right_event_type_tokens = _event_type_token_set(right_facts.get("event_type"))
    event_type_compared = bool(left_event_type_tokens and right_event_type_tokens)
    event_type_compatible = "event_type" in anchors or _event_type_anchor_present(left_facts, right_facts)
    has_core_event_anchor = (
        event_type_compatible
        or "identifying_detail" in anchors
        or ("event_context" in anchors and not event_type_compared)
    )
    scope_values = {str(candidate_issue.get("issue_scope") or ""), str(existing_issue.get("issue_scope") or "")}
    ongoing_or_series_reuse = "ONGOING_CASE" in scope_values or scope_values == {"EVENT_SERIES"}
    has_context = bool(anchors)
    hard_conflict = _has_hard_case_conflict(blocking_conflicts)
    decision = "UNKNOWN"
    if hard_conflict:
        decision = "DIFFERENT_ISSUE"
    elif event_type_compared and not event_type_compatible and "identifying_detail" not in anchors:
        if (
            ongoing_or_series_reuse
            and bool(merge_decision.get("case_anchor_compatible"))
            and semantic_similarity >= settings.issue_detection_member_borderline_threshold
            and {"entity", "event_context"}.issubset(anchors)
        ):
            decision = "SAME_CASE_UPDATE"
        else:
            decision = "RELATED_CONTEXT" if has_context else "UNKNOWN"
    elif not bool(merge_decision.get("case_anchor_compatible")):
        decision = "RELATED_CONTEXT" if has_context else "UNKNOWN"
    elif not has_core_event_anchor:
        decision = "RELATED_CONTEXT" if has_context else "UNKNOWN"
    elif same_parent_event:
        decision = (
            "SAME_CASE_UPDATE"
            if blocking_conflicts or merge_decision.get("decision") == "MERGE_CANDIDATE"
            else "SAME_ISSUE"
        )
    elif (
        merge_decision.get("decision") in {"AUTO_MERGE", "MERGE_CANDIDATE"}
        and semantic_similarity >= settings.issue_detection_member_borderline_threshold
        and (anchors & {"entity", "identifying_detail", "event_context", "event_type"})
    ):
        decision = (
            "SAME_ISSUE"
            if merge_score >= settings.issue_detection_existing_issue_threshold
            and not _has_auto_action_conflict(blocking_conflicts)
            else "SAME_CASE_UPDATE"
        )
    elif has_context:
        decision = "RELATED_CONTEXT"
    return {
        "issue_level_decision": decision,
        "issue_reuse_allowed": decision in _ISSUE_REUSE_ALLOWED_DECISIONS,
        "issue_level_merge_decision": merge_decision.get("decision"),
        "issue_level_merge_score": merge_score,
    }


def _best_cluster_issue_match(
    *,
    cluster: IssueCluster,
    issue_metadata: dict[str, Any],
    representation_embedding: list[float],
    platform: str | None = None,
    source_type: str = "CLUSTER",
) -> dict[str, Any] | None:
    cluster_facts = _issue_facts(issue_metadata)
    active_issues = list_active_issues(
        primary_topic=None if platform else cluster.primary_topic,
        window_days=settings.issue_detection_candidate_window_days,
        platform=platform,
        assignment_version=settings.issue_detection_assignment_version if platform else None,
        limit=settings.issue_detection_max_clusters_per_run * 20 if platform else None,
    )
    normal_match = _best_cluster_issue_match_from_candidates(
        cluster=cluster,
        issue_metadata=issue_metadata,
        representation_embedding=representation_embedding,
        cluster_facts=cluster_facts,
        issues=active_issues,
        reopen_closed=False,
        source_type=source_type,
    )
    if _is_existing_issue_match_assignable(normal_match):
        return normal_match
    closed_match = _best_cluster_issue_match_from_candidates(
        cluster=cluster,
        issue_metadata=issue_metadata,
        representation_embedding=representation_embedding,
        cluster_facts=cluster_facts,
        issues=list_recent_closed_issues(
            primary_topic=cluster.primary_topic,
            window_days=settings.issue_detection_reopen_window_days,
        ),
        reopen_closed=True,
        source_type=source_type,
    )
    return closed_match or normal_match


def _best_cluster_issue_match_from_candidates(
    *,
    cluster: IssueCluster,
    issue_metadata: dict[str, Any],
    representation_embedding: list[float],
    cluster_facts: dict[str, Any],
    issues: list[dict[str, Any]],
    reopen_closed: bool,
    source_type: str,
) -> dict[str, Any] | None:
    best_match: dict[str, Any] | None = None
    best_valid_match: dict[str, Any] | None = None
    candidate_issue = _candidate_issue_payload(
        cluster=cluster,
        issue_metadata=issue_metadata,
        representation_embedding=representation_embedding,
    )
    for issue in issues:
        subtopic_mismatch = not _subtopic_compatible(cluster.subtopic, issue.get("subtopic"))
        if not _should_compare_despite_subtopic_mismatch(
            left_subtopic=cluster.subtopic,
            right_subtopic=issue.get("subtopic"),
            left_facts=cluster_facts,
            right_facts=_issue_facts(issue),
            left_scope=issue_metadata.get("issue_scope"),
            right_scope=issue.get("issue_scope"),
        ):
            logger.warning(
                "Issue detection cluster existing issue skipped: cluster_id=%s issue_id=%s reason=subtopic_mismatch_without_case_anchor cluster_subtopic=%s issue_subtopic=%s reopen_closed=%s",
                cluster.cluster_id,
                issue["id"],
                cluster.subtopic,
                issue.get("subtopic"),
                reopen_closed,
            )
            continue
        candidate_match = _score_issue_candidate(
            query_embedding=representation_embedding,
            query_facts=cluster_facts,
            issue=issue,
            subtopic_mismatch=subtopic_mismatch,
        )
        candidate_match = {**candidate_match, "target_issue": issue}
        if reopen_closed:
            reopen_decision = _closed_issue_reopen_decision(
                cluster=cluster,
                issue_metadata=issue_metadata,
                representation_embedding=representation_embedding,
                issue=issue,
            )
            candidate_match = {
                **candidate_match,
                "reopen_candidate": True,
                "merge_score": float(reopen_decision["merge_score"]),
                "shared_case_anchors": list(reopen_decision["shared_case_anchors"]),
                "event_consistency_reasons": list(reopen_decision["conflict_reasons"]),
                "case_anchor_compatible": bool(reopen_decision["case_anchor_compatible"]),
                "same_parent_event": bool(reopen_decision["same_parent_event"]),
                "assignment_reason": "reopen_closed_issue_by_strong_cluster_match",
            }
            logger.warning(
                "Issue detection closed issue reopen candidate scored: cluster_id=%s issue_id=%s merge_score=%.4f canonical_similarity=%.4f centroid_similarity=%.4f similarity=%.4f shared_case_anchors=%s conflict_reasons=%s valid_reopen=%s subtopic_mismatch=%s",
                cluster.cluster_id,
                candidate_match["issue_id"],
                candidate_match["merge_score"],
                candidate_match["canonical_similarity"],
                candidate_match["centroid_similarity"],
                candidate_match["similarity"],
                candidate_match["shared_case_anchors"],
                candidate_match["event_consistency_reasons"],
                _is_closed_issue_reopen_match(candidate_match),
                subtopic_mismatch,
            )
        else:
            issue_reuse_decision = _cluster_same_event_reuse_decision(
                candidate_issue=candidate_issue,
                existing_issue=issue,
                candidate_match=candidate_match,
                source_type=source_type,
            )
            candidate_match = {**candidate_match, **issue_reuse_decision}
            logger.warning(
                "Issue detection cluster existing issue candidate scored: cluster_id=%s issue_id=%s canonical_similarity=%.4f centroid_similarity=%.4f similarity=%.4f shared_case_anchors=%s conflict_reasons=%s relation_type=%s issue_level_decision=%s issue_reuse_allowed=%s subtopic_mismatch=%s",
                cluster.cluster_id,
                candidate_match["issue_id"],
                candidate_match["canonical_similarity"],
                candidate_match["centroid_similarity"],
                candidate_match["similarity"],
                candidate_match["shared_case_anchors"],
                candidate_match["event_consistency_reasons"],
                candidate_match["relation_type"],
                candidate_match["issue_level_decision"],
                candidate_match["issue_reuse_allowed"],
                subtopic_mismatch,
            )
        score_key = "merge_score" if reopen_closed else "similarity"
        if best_match is None or float(candidate_match.get(score_key) or 0.0) > float(best_match.get(score_key) or 0.0):
            best_match = candidate_match
        is_valid = (
            _is_closed_issue_reopen_match(candidate_match)
            if reopen_closed
            else _is_existing_issue_match_assignable(candidate_match)
        )
        if is_valid and (
            best_valid_match is None
            or float(candidate_match.get(score_key) or 0.0) > float(best_valid_match.get(score_key) or 0.0)
        ):
            best_valid_match = candidate_match
    return best_valid_match or best_match


def _closed_issue_reopen_decision(
    *,
    cluster: IssueCluster,
    issue_metadata: dict[str, Any],
    representation_embedding: list[float],
    issue: dict[str, Any],
) -> dict[str, Any]:
    proposed_issue = _candidate_issue_payload(
        cluster=cluster,
        issue_metadata=issue_metadata,
        representation_embedding=representation_embedding,
    )
    return _issue_merge_decision(proposed_issue, issue)


def _write_faiss_index(*, name: str, vectors: list[list[float]], ids: list[int]) -> None:
    if not vectors:
        return
    try:
        import faiss
        import numpy as np
    except ImportError:
        return

    base_path = Path(settings.issue_detection_faiss_path)
    base_path.mkdir(parents=True, exist_ok=True)
    matrix = np.array(vectors, dtype="float32")
    index = faiss.IndexFlatIP(matrix.shape[1])
    index.add(matrix)
    faiss.write_index(index, str(base_path / f"{name}.index"))
    (base_path / f"{name}.ids.json").write_text(json.dumps(ids), encoding="utf-8")


def _cluster_range(payload: IssueDetectionRunRequest) -> tuple[datetime, datetime]:
    range_days = settings.issue_detection_backfill_days if payload.backfill_mode else _cluster_window_days(payload)
    range_end = datetime.now(UTC)
    return range_end - timedelta(days=range_days), range_end


def _cluster_window_days(payload: IssueDetectionRunRequest) -> int:
    configured_window_days = int(settings.issue_detection_cluster_window_days)
    if payload.backfill_mode and configured_window_days == DEFAULT_CLUSTER_WINDOW_DAYS:
        return DEFAULT_BACKFILL_CLUSTER_WINDOW_DAYS
    return configured_window_days


def _cluster_snapshot_payload(cluster: IssueCluster) -> dict[str, Any]:
    return {
        "cluster_id": cluster.cluster_id,
        "primary_topic": cluster.primary_topic,
        "subtopic": cluster.subtopic,
        "status": cluster.preview_status,
        "dominant_subtopic": cluster.subtopic,
        "subtopic_distribution": cluster.subtopic_distribution or {},
        "subtopic_consistency_ratio": cluster.subtopic_consistency_ratio,
        "mean_pairwise_similarity": cluster.mean_pairwise_similarity,
        "min_pairwise_similarity": cluster.min_pairwise_similarity,
        "p10_pairwise_similarity": cluster.p10_pairwise_similarity,
        "cluster_diameter": cluster.cluster_diameter,
        "detected_subcluster_count": cluster.detected_subcluster_count,
        "members": cluster.members,
    }


def _cluster_pending(payload: IssueDetectionRunRequest) -> list[IssueCluster]:
    try:
        import hdbscan
    except ImportError as exc:
        raise IssueDetectionError("hdbscan belum terpasang.") from exc

    cluster_window_days = _cluster_window_days(payload)
    candidates = list_cluster_candidates(
        platform=payload.platform,
        embedding_model=settings.issue_detection_embedding_model,
        embedding_version=settings.issue_detection_embedding_version,
        assignment_version=settings.issue_detection_assignment_version,
        backfill_days=settings.issue_detection_backfill_days if payload.backfill_mode else cluster_window_days,
        limit=None,
        force_reprocess=payload.force_reprocess,
    )
    grouped = _group_cluster_candidates_by_window(candidates, payload=payload)
    candidate_status_counts = _assignment_status_distribution(candidates)
    logger.warning(
        "Issue detection clustering candidates loaded: platform=%s backfill_mode=%s cluster_window_days=%s groups=%s total_contents=%s assignment_status_distribution=%s low_confidence_retry_limit=%s",
        payload.platform,
        payload.backfill_mode,
        cluster_window_days,
        len(grouped),
        sum(len(members) for members in grouped.values()),
        candidate_status_counts,
        settings.issue_detection_low_confidence_cluster_retry_limit,
    )
    if grouped:
        logger.warning(
            "Issue detection clustering topic distribution: platform=%s distribution=%s",
            payload.platform,
            {topic: len(members) for topic, members in grouped.items()},
        )
    if not grouped:
        _log_candidate_diagnostics(payload.platform)
    clusters: list[IssueCluster] = []
    clustered_content_ids: set[int] = set()
    for group_key, members in grouped.items():
        topic, window_start, window_end = _parse_group_key(group_key)
        subtopic_distribution = _subtopic_distribution(members)
        logger.warning(
            "Issue detection clustering group candidates: topic=%s window=%s..%s candidate_count=%s subtopic_distribution=%s",
            topic,
            window_start.isoformat(),
            window_end.isoformat(),
            len(members),
            subtopic_distribution,
        )
        members = [member for member in members if int(member["id"]) not in clustered_content_ids]
        if len(members) < settings.issue_detection_cluster_min_contents:
            logger.warning(
                "Issue detection cluster rejected: topic=%s window=%s..%s reason=below_min_contents member_count=%s min_contents=%s subtopic_distribution=%s",
                topic,
                window_start.isoformat(),
                window_end.isoformat(),
                len(members),
                settings.issue_detection_cluster_min_contents,
                _subtopic_distribution(members),
            )
            continue
        clusterer = hdbscan.HDBSCAN(
            min_cluster_size=settings.issue_detection_cluster_min_contents,
            min_samples=settings.issue_detection_hdbscan_min_samples,
            metric="euclidean",
            prediction_data=False,
        )
        with warnings.catch_warnings():
            warnings.filterwarnings(
                "ignore",
                message=".*force_all_finite.*ensure_all_finite.*",
                category=FutureWarning,
            )
            labels = clusterer.fit_predict([member["embedding"] for member in members])
        probabilities = getattr(clusterer, "probabilities_", [None] * len(members))
        outlier_scores = getattr(clusterer, "outlier_scores_", [None] * len(members))
        logger.warning(
            "Issue detection clustering labels: topic=%s window=%s..%s candidates=%s subtopic_distribution=%s labels=%s noise_count=%s cluster_count=%s",
            topic,
            window_start.isoformat(),
            window_end.isoformat(),
            len(members),
            _subtopic_distribution(members),
            _cluster_label_distribution(labels),
            _cluster_label_distribution(labels).get(-1, 0),
            len([label for label in set(labels) if int(label) != -1]),
        )
        for label in sorted(set(labels)):
            if label == -1:
                continue
            labeled_members = []
            for member, member_label, probability, outlier_score in zip(
                members,
                labels,
                probabilities,
                outlier_scores,
                strict=True,
            ):
                if int(member_label) != int(label):
                    continue
                labeled = dict(member)
                labeled["cluster_probability"] = float(probability) if probability is not None else None
                labeled["cluster_outlier_score"] = float(outlier_score) if outlier_score is not None else None
                labeled_members.append(labeled)
            subclusters = _split_cluster_with_agglomerative(
                topic=topic,
                subtopic=_dominant_subtopic(labeled_members),
                label=int(label),
                members=labeled_members,
                window_start=window_start,
                window_end=window_end,
            )
            for subcluster_index, subcluster_members in enumerate(subclusters, start=1):
                cluster = _build_valid_cluster(
                    topic,
                    _dominant_subtopic(subcluster_members),
                    int(label),
                    subcluster_members,
                    subcluster_index=subcluster_index,
                    detected_subcluster_count=len(subclusters),
                    window_start=window_start,
                    window_end=window_end,
                )
                if cluster is not None:
                    refined_clusters = _refine_candidate_clusters([cluster])
                    clusters.extend(refined_clusters)
                    clustered_content_ids.update(
                        int(item["id"])
                        for refined_cluster in refined_clusters
                        for item in refined_cluster.members
                    )
                    if len(clusters) >= settings.issue_detection_max_clusters_per_run:
                        return clusters[: settings.issue_detection_max_clusters_per_run]
    return clusters


def _build_valid_cluster(
    topic: str,
    subtopic: str | None,
    label: int,
    members: list[dict[str, Any]],
    *,
    subcluster_index: int,
    detected_subcluster_count: int,
    window_start: datetime,
    window_end: datetime,
) -> IssueCluster | None:
    if len(members) < settings.issue_detection_cluster_min_contents:
        logger.warning(
            "Issue detection cluster rejected: topic=%s subtopic=%s label=%s window=%s..%s reason=below_min_contents member_count=%s min_contents=%s",
            topic,
            subtopic,
            label,
            window_start.isoformat(),
            window_end.isoformat(),
            len(members),
            settings.issue_detection_cluster_min_contents,
        )
        return None
    valid_members, excluded_members = _exclude_low_membership_members(members)
    if excluded_members:
        logger.warning(
            "Issue detection cluster membership filtered: topic=%s subtopic=%s label=%s window=%s..%s excluded_ids=%s probabilities=%s",
            topic,
            subtopic,
            label,
            window_start.isoformat(),
            window_end.isoformat(),
            [int(item["id"]) for item in excluded_members],
            {int(item["id"]): item.get("cluster_probability") for item in excluded_members},
        )
    if len(valid_members) < settings.issue_detection_cluster_min_contents:
        logger.warning(
            "Issue detection cluster rejected: topic=%s subtopic=%s label=%s window=%s..%s reason=low_membership member_count=%s min_contents=%s",
            topic,
            subtopic,
            label,
            window_start.isoformat(),
            window_end.isoformat(),
            len(valid_members),
            settings.issue_detection_cluster_min_contents,
        )
        return None
    valid_members, metadata_excluded_members = _refine_cluster_members_by_event_metadata(valid_members)
    if metadata_excluded_members:
        logger.warning(
            "Issue detection cluster metadata refined: topic=%s subtopic=%s label=%s window=%s..%s excluded_ids=%s remaining_count=%s",
            topic,
            subtopic,
            label,
            window_start.isoformat(),
            window_end.isoformat(),
            [int(item["id"]) for item in metadata_excluded_members],
            len(valid_members),
        )
    vectors = [member["embedding"] for member in valid_members]
    metrics = _cluster_quality_metrics(vectors)
    cohesion = metrics["mean_pairwise_similarity"]
    if cohesion < settings.issue_detection_cluster_cohesion_threshold:
        logger.warning(
            "Issue detection cluster rejected: topic=%s subtopic=%s label=%s window=%s..%s reason=low_cohesion cohesion=%.4f threshold=%.4f member_count=%s",
            topic,
            subtopic,
            label,
            window_start.isoformat(),
            window_end.isoformat(),
            cohesion,
            settings.issue_detection_cluster_cohesion_threshold,
            len(valid_members),
        )
        return None
    if metrics["p10_pairwise_similarity"] < settings.issue_detection_cluster_p10_similarity_threshold:
        logger.warning(
            "Issue detection cluster rejected: topic=%s subtopic=%s label=%s subcluster=%s window=%s..%s reason=low_p10_similarity p10=%.4f threshold=%.4f member_count=%s",
            topic,
            subtopic,
            label,
            subcluster_index,
            window_start.isoformat(),
            window_end.isoformat(),
            metrics["p10_pairwise_similarity"],
            settings.issue_detection_cluster_p10_similarity_threshold,
            len(valid_members),
        )
        return None
    duplicate_dominance = _duplicate_dominance(vectors)
    if duplicate_dominance > settings.issue_detection_duplicate_dominance_threshold:
        logger.warning(
            "Issue detection cluster rejected: topic=%s subtopic=%s label=%s window=%s..%s reason=duplicate_dominance dominance=%.4f threshold=%.4f member_count=%s",
            topic,
            subtopic,
            label,
            window_start.isoformat(),
            window_end.isoformat(),
            duplicate_dominance,
            settings.issue_detection_duplicate_dominance_threshold,
            len(valid_members),
        )
        return None
    subtopic_distribution = _subtopic_distribution(valid_members)
    dominant_subtopic = _dominant_subtopic(valid_members)
    dominant_ratio = _subtopic_consistency_ratio(valid_members)
    if dominant_ratio < settings.issue_detection_cluster_dominant_subtopic_ratio_threshold:
        logger.warning(
            "Issue detection cluster subtopic diagnostic: topic=%s dominant_subtopic=%s label=%s window=%s..%s subtopic_consistency_ratio=%.4f threshold=%s member_count=%s subtopic_distribution=%s",
            topic,
            dominant_subtopic,
            label,
            window_start.isoformat(),
            window_end.isoformat(),
            dominant_ratio,
            settings.issue_detection_cluster_dominant_subtopic_ratio_threshold,
            len(valid_members),
            subtopic_distribution,
        )
    centroid = _centroid(vectors)
    representatives = _representative_members(valid_members, centroid)
    logger.warning(
        "Issue detection cluster accepted: topic=%s dominant_subtopic=%s label=%s subcluster=%s/%s window=%s..%s member_count=%s mean_pairwise_similarity=%.4f min_pairwise_similarity=%.4f p10_pairwise_similarity=%.4f cluster_diameter=%.4f subtopic_consistency_ratio=%.4f subtopic_distribution=%s representative_content_ids=%s",
        topic,
        dominant_subtopic,
        label,
        subcluster_index,
        detected_subcluster_count,
        window_start.isoformat(),
        window_end.isoformat(),
        len(valid_members),
        metrics["mean_pairwise_similarity"],
        metrics["min_pairwise_similarity"],
        metrics["p10_pairwise_similarity"],
        metrics["cluster_diameter"],
        dominant_ratio,
        subtopic_distribution,
        [int(item["id"]) for item in representatives],
    )
    return IssueCluster(
        cluster_id=_build_cluster_id(
            topic=topic,
            subtopic=subtopic,
            window_start=window_start,
            window_end=window_end,
            label=(label * 100) + subcluster_index,
            members=valid_members,
        ),
        primary_topic=topic,
        subtopic=dominant_subtopic,
        members=valid_members,
        centroid=centroid,
        cohesion=cohesion,
        mean_pairwise_similarity=metrics["mean_pairwise_similarity"],
        min_pairwise_similarity=metrics["min_pairwise_similarity"],
        p10_pairwise_similarity=metrics["p10_pairwise_similarity"],
        cluster_diameter=metrics["cluster_diameter"],
        detected_subcluster_count=detected_subcluster_count,
        representative_content_ids=[int(item["id"]) for item in representatives],
        window_start=window_start,
        window_end=window_end,
        subtopic_distribution=subtopic_distribution,
        subtopic_consistency_ratio=dominant_ratio,
    )


def _group_cluster_candidates_by_window(
    candidates: list[dict[str, Any]],
    *,
    payload: IssueDetectionRunRequest,
) -> dict[str, list[dict[str, Any]]]:
    if not candidates:
        return {}
    now = datetime.now(UTC)
    window_days = _cluster_window_days(payload)
    range_days = settings.issue_detection_backfill_days if payload.backfill_mode else window_days
    windows = _build_cluster_windows(
        now=now,
        range_days=range_days,
        window_days=window_days,
        step_days=window_days,
    )
    grouped: dict[str, list[dict[str, Any]]] = {}
    for candidate in candidates:
        seen_at = _coerce_datetime_utc(candidate.get("seen_at"))
        if seen_at is None:
            continue
        topic = str(candidate["primary_topic"])
        for window_start, window_end in windows:
            if window_start <= seen_at < window_end:
                key = _group_key(topic, window_start, window_end)
                bucket = grouped.setdefault(key, [])
                if len(bucket) < settings.issue_detection_max_cluster_contents_per_topic:
                    bucket.append(candidate)
    return grouped


def _cluster_from_stored(item: dict[str, Any]) -> IssueCluster:
    members = list(item["members"])
    vectors = [member["embedding"] for member in members]
    centroid = _centroid(vectors)
    metrics = _cluster_quality_metrics(vectors)
    representatives = _representative_members(members, centroid)
    return IssueCluster(
        cluster_id=str(item["cluster_id"]),
        primary_topic=str(item["primary_topic"]),
        subtopic=item.get("subtopic") or _dominant_subtopic(members),
        members=members,
        centroid=centroid,
        cohesion=metrics["mean_pairwise_similarity"],
        mean_pairwise_similarity=metrics["mean_pairwise_similarity"],
        min_pairwise_similarity=metrics["min_pairwise_similarity"],
        p10_pairwise_similarity=metrics["p10_pairwise_similarity"],
        cluster_diameter=metrics["cluster_diameter"],
        detected_subcluster_count=int(item.get("detected_subcluster_count") or 1),
        representative_content_ids=[int(member["id"]) for member in representatives],
        subtopic_distribution=_subtopic_distribution(members),
        subtopic_consistency_ratio=_subtopic_consistency_ratio(members),
    )


def _micro_clusters_from_pending(
    payload: IssueDetectionRunRequest,
    *,
    excluded_content_ids: set[int],
    limit: int,
) -> list[IssueCluster]:
    if limit <= 0:
        return []
    candidates = [
        item
        for item in list_cluster_candidates(
            platform=payload.platform,
            embedding_model=settings.issue_detection_embedding_model,
            embedding_version=settings.issue_detection_embedding_version,
            assignment_version=settings.issue_detection_assignment_version,
            backfill_days=settings.issue_detection_backfill_days if payload.backfill_mode else _cluster_window_days(payload),
            limit=None,
            force_reprocess=False,
        )
        if int(item["id"]) not in excluded_content_ids
    ]
    grouped = _group_cluster_candidates_by_window(candidates, payload=payload)
    micro_clusters: list[IssueCluster] = []
    for group_key, members in grouped.items():
        if len(members) < 1 or len(members) >= settings.issue_detection_cluster_min_contents:
            continue
        topic, window_start, window_end = _parse_group_key(group_key)
        vectors = [member["embedding"] for member in members]
        metrics = _cluster_quality_metrics(vectors)
        centroid = _centroid(vectors)
        label = int(sha1(f"micro:{group_key}:{_ids_hash(members)}".encode("utf-8")).hexdigest()[:6], 16)
        cluster = IssueCluster(
            cluster_id=_build_cluster_id(
                topic=topic,
                subtopic=_dominant_subtopic(members),
                window_start=window_start,
                window_end=window_end,
                label=label,
                members=members,
            ),
            primary_topic=topic,
            subtopic=_dominant_subtopic(members),
            members=members,
            centroid=centroid,
            cohesion=metrics["mean_pairwise_similarity"],
            mean_pairwise_similarity=metrics["mean_pairwise_similarity"],
            min_pairwise_similarity=metrics["min_pairwise_similarity"],
            p10_pairwise_similarity=metrics["p10_pairwise_similarity"],
            cluster_diameter=metrics["cluster_diameter"],
            detected_subcluster_count=1,
            representative_content_ids=[int(item["id"]) for item in _representative_members(members, centroid)],
            window_start=window_start,
            window_end=window_end,
            subtopic_distribution=_subtopic_distribution(members),
            subtopic_consistency_ratio=_subtopic_consistency_ratio(members),
            source_type="MICRO_CLUSTER",
        )
        micro_clusters.append(cluster)
        if len(micro_clusters) >= limit:
            break
    if micro_clusters:
        logger.warning(
            "Issue detection micro clusters prepared: platform=%s micro_clusters=%s contents=%s",
            payload.platform,
            len(micro_clusters),
            sum(len(cluster.members) for cluster in micro_clusters),
        )
    return micro_clusters


def _refine_candidate_clusters(clusters: list[IssueCluster]) -> list[IssueCluster]:
    if not clusters:
        return []
    refined: list[IssueCluster] = []
    unchanged = 0
    split = 0
    singleton_pending = 0
    groups_below_min_size = 0
    for cluster in clusters:
        groups = _refined_member_groups(cluster.members)
        eligible_groups = [
            group
            for group in groups
            if len(group) >= settings.issue_refinement_min_group_size
        ]
        singleton_pending += sum(1 for group in groups if len(group) == 1)
        groups_below_min_size += sum(1 for group in groups if 1 < len(group) < settings.issue_refinement_min_group_size)
        if len(eligible_groups) == 1 and len(eligible_groups[0]) == len(cluster.members):
            unchanged += 1
            refined.append(cluster)
            continue
        split += 1
        logger.warning(
            "Issue detection cluster refinement split: coarse_cluster_id=%s original_member_ids=%s refined_groups=%s min_group_size=%s",
            cluster.cluster_id,
            [int(item["id"]) for item in cluster.members],
            [[int(item["id"]) for item in group] for group in groups],
            settings.issue_refinement_min_group_size,
        )
        for index, group in enumerate(eligible_groups, start=1):
            refined.append(_refined_cluster_from_members(cluster, group, index=index, group_count=len(groups)))
    logger.warning(
        "Issue detection cluster refinement finished: coarse_clusters=%s coarse_members=%s clusters_unchanged=%s clusters_split=%s refined_clusters=%s refined_members=%s singleton_pending=%s groups_below_min_size=%s",
        len(clusters),
        sum(len(cluster.members) for cluster in clusters),
        unchanged,
        split,
        len(refined),
        sum(len(cluster.members) for cluster in refined),
        singleton_pending,
        groups_below_min_size,
    )
    return refined


def _refined_member_groups(members: list[dict[str, Any]]) -> list[list[dict[str, Any]]]:
    if len(members) < settings.issue_refinement_min_group_size:
        return [members]
    try:
        vectors = _encode_texts(
            [_build_embedding_input(_refinement_event_representation(member)) for member in members]
        )
    except Exception:
        logger.exception(
            "Issue detection cluster refinement skipped: reason=event_representation_embedding_failed member_ids=%s",
            [int(item["id"]) for item in members],
        )
        return [members]
    token_profile = _refinement_token_profile(members)
    adjacency: dict[int, set[int]] = {index: set() for index in range(len(members))}
    pair_details: dict[tuple[int, int], dict[str, Any]] = {}
    for left_index, left in enumerate(members):
        for right_index in range(left_index + 1, len(members)):
            right = members[right_index]
            similarity = _cosine(vectors[left_index], vectors[right_index])
            anchors = _refinement_shared_anchors(left, right, token_profile=token_profile)
            supporting = _refinement_supporting_evidence(left, right)
            connected_reason = _refinement_connected_reason(similarity=similarity, anchors=anchors)
            pair_details[(left_index, right_index)] = {
                "member_a": int(left["id"]),
                "member_b": int(right["id"]),
                "similarity": round(similarity, 4),
                "shared_anchor": anchors,
                "supporting_evidence": supporting,
                "connected_reason": connected_reason,
            }
            if connected_reason is not None:
                adjacency[left_index].add(right_index)
                adjacency[right_index].add(left_index)
    groups: list[list[dict[str, Any]]] = []
    visited: set[int] = set()
    for index in range(len(members)):
        if index in visited:
            continue
        stack = [index]
        component: list[int] = []
        visited.add(index)
        while stack:
            current = stack.pop()
            component.append(current)
            for neighbor in sorted(adjacency[current]):
                if neighbor in visited:
                    continue
                visited.add(neighbor)
                stack.append(neighbor)
        groups.extend(
            [members[item_index] for item_index in group]
            for group in _purify_refinement_component(sorted(component), pair_details=pair_details, members=members)
        )
    logger.debug(
        "Issue detection cluster refinement graph: member_ids=%s pairwise_edges=%s initial_components=%s final_groups=%s",
        [int(item["id"]) for item in members],
        [detail for detail in pair_details.values() if detail["connected_reason"] is not None],
        _refinement_components_from_adjacency(adjacency),
        [[int(item["id"]) for item in group] for group in groups],
    )
    return groups


def _refinement_connected_reason(*, similarity: float, anchors: list[str]) -> str | None:
    if not _refinement_anchors_support_edge(anchors):
        return None
    if similarity >= settings.issue_refinement_similarity_high:
        return "high_similarity_with_strong_anchor"
    if similarity >= settings.issue_refinement_similarity_low:
        return "low_similarity_with_strong_anchor"
    return None


def _refinement_anchors_support_edge(anchors: list[str]) -> bool:
    anchor_set = set(anchors)
    return "event_context" in anchor_set or "location" in anchor_set


def _refinement_pair_detail(
    pair_details: dict[tuple[int, int], dict[str, Any]],
    left_index: int,
    right_index: int,
) -> dict[str, Any]:
    key = (left_index, right_index) if left_index < right_index else (right_index, left_index)
    return pair_details.get(key, {"similarity": 1.0, "shared_anchor": []})


def _purify_refinement_component(
    component: list[int],
    *,
    pair_details: dict[tuple[int, int], dict[str, Any]],
    members: list[dict[str, Any]],
) -> list[list[int]]:
    if len(component) <= 1:
        return [component]
    averages: dict[int, float] = {}
    for index in component:
        similarities = [
            float(_refinement_pair_detail(pair_details, index, other)["similarity"])
            for other in component
            if other != index
        ]
        averages[index] = sum(similarities) / len(similarities) if similarities else 1.0
    medoid = max(component, key=lambda index: (averages[index], -index))
    kept: list[int] = []
    removed: list[int] = []
    member_purity: list[dict[str, Any]] = []
    for index in component:
        if index == medoid:
            kept.append(index)
            member_purity.append(
                {
                    "content_id": int(members[index]["id"]),
                    "similarity_to_medoid": 1.0,
                    "strong_anchor": [],
                    "decision": "KEEP_MEDOID",
                }
            )
            continue
        detail = _refinement_pair_detail(pair_details, index, medoid)
        similarity = float(detail["similarity"])
        anchors = list(detail.get("shared_anchor") or [])
        keep = _refinement_anchors_support_edge(anchors) and (
            similarity >= settings.issue_refinement_similarity_high
            or similarity >= settings.issue_refinement_member_min_similarity
        )
        if keep:
            kept.append(index)
        else:
            removed.append(index)
        member_purity.append(
            {
                "content_id": int(members[index]["id"]),
                "similarity_to_medoid": round(similarity, 4),
                "strong_anchor": anchors,
                "decision": "KEEP" if keep else "REMOVE",
            }
        )
    logger.debug(
        "Issue detection cluster refinement purity: component=%s component_medoid=%s medoid_average_similarity=%.4f member_purity=%s",
        [int(members[index]["id"]) for index in component],
        int(members[medoid]["id"]),
        averages[medoid],
        member_purity,
    )
    if not removed:
        return [component]
    purified_groups = [sorted(kept)] if kept else []
    if len(removed) == len(component):
        return [[index] for index in sorted(removed)]
    for group in _refinement_components_from_indices(removed, pair_details=pair_details):
        purified_groups.extend(_purify_refinement_component(group, pair_details=pair_details, members=members))
    return purified_groups


def _refinement_components_from_indices(
    indices: list[int],
    *,
    pair_details: dict[tuple[int, int], dict[str, Any]],
) -> list[list[int]]:
    index_set = set(indices)
    adjacency = {index: set() for index in indices}
    for (left, right), detail in pair_details.items():
        if left not in index_set or right not in index_set:
            continue
        if detail.get("connected_reason") is None:
            continue
        adjacency[left].add(right)
        adjacency[right].add(left)
    return _refinement_components_from_adjacency(adjacency)


def _refinement_components_from_adjacency(adjacency: dict[int, set[int]]) -> list[list[int]]:
    groups: list[list[int]] = []
    visited: set[int] = set()
    for index in sorted(adjacency):
        if index in visited:
            continue
        stack = [index]
        group: list[int] = []
        visited.add(index)
        while stack:
            current = stack.pop()
            group.append(current)
            for neighbor in sorted(adjacency[current]):
                if neighbor in visited:
                    continue
                visited.add(neighbor)
                stack.append(neighbor)
        groups.append(sorted(group))
    return groups


def _refinement_event_representation(member: dict[str, Any]) -> str:
    parts = [
        f"event: {str(member.get('main_event') or '').strip()}",
        f"entity: {str(member.get('main_entity') or '').strip()}",
        f"location: {str(member.get('location') or '').strip()}",
        f"date: {_normalize_event_date(member.get('event_date')) or ''}",
    ]
    if not str(member.get("main_event") or "").strip():
        parts.append(f"text: {_limit_text_tokens(str(member.get('caption_clean') or ''), 80)}")
    return "\n".join(parts)


def _refinement_shared_anchors(
    left: dict[str, Any],
    right: dict[str, Any],
    *,
    token_profile: dict[str, Any] | None = None,
) -> list[str]:
    anchors: list[str] = []
    if _event_context_similar(
        left.get("main_event"),
        right.get("main_event"),
        token_profile=token_profile,
    ) or _member_context_similar(left, right, token_profile=token_profile):
        anchors.append("event_context")
    left_location = _normalize_fact_text(left.get("location"))
    right_location = _normalize_fact_text(right.get("location"))
    if left_location and right_location and _specific_locations_similar(
        left_location,
        right_location,
        token_profile=token_profile,
    ):
        anchors.append("location")
    left_entity = _normalize_fact_text(left.get("main_entity"))
    right_entity = _normalize_fact_text(right.get("main_entity"))
    if left_entity and right_entity and _specific_facts_similar(
        left_entity,
        right_entity,
        token_profile=token_profile,
    ):
        anchors.append("entity")
    return anchors


def _member_context_similar(
    left: dict[str, Any],
    right: dict[str, Any],
    *,
    token_profile: dict[str, Any] | None = None,
) -> bool:
    left_tokens = _member_context_anchor_tokens(left, token_profile=token_profile)
    right_tokens = _member_context_anchor_tokens(right, token_profile=token_profile)
    shared_tokens = left_tokens & right_tokens
    if len(shared_tokens) >= 2:
        return True
    return bool(shared_tokens) and any(
        _is_identifier_context_token(token, token_profile=token_profile)
        for token in shared_tokens
    )


def _member_context_anchor_tokens(
    member: dict[str, Any],
    *,
    token_profile: dict[str, Any] | None = None,
) -> set[str]:
    context_tokens = set(_specific_anchor_tokens(member.get("main_event"), token_profile=token_profile))
    context_tokens.update(_raw_named_anchor_tokens(member.get("main_event")))
    context_tokens.update(_raw_named_anchor_tokens(member.get("caption_clean")))
    excluded_tokens = set(_fact_tokens(member.get("main_entity"))) | set(_fact_tokens(member.get("location")))
    acronym_tokens = set((token_profile or {}).get("acronym_tokens") or set())
    return {
        token
        for token in context_tokens
        if token in acronym_tokens or token not in excluded_tokens
    }


def _event_context_similar(
    left: Any,
    right: Any,
    *,
    token_profile: dict[str, Any] | None = None,
) -> bool:
    left_text = _normalize_fact_text(left)
    right_text = _normalize_fact_text(right)
    if not left_text or not right_text:
        return False
    left_tokens = set(_specific_anchor_tokens(left, token_profile=token_profile))
    right_tokens = set(_specific_anchor_tokens(right, token_profile=token_profile))
    if left_tokens and right_tokens:
        shared_tokens = left_tokens & right_tokens
        overlap = len(shared_tokens) / max(1, min(len(left_tokens), len(right_tokens)))
        if overlap >= 0.25 and _shared_context_tokens_sufficient(shared_tokens, token_profile=token_profile):
            return True
    shared_tokens = {
        token
        for token in set(_fact_tokens(left_text)) & set(_fact_tokens(right_text))
        if len(token) >= 4
    }
    return len(shared_tokens) >= 2 and any(
        _is_distinctive_event_token(token, token_profile=token_profile)
        for token in shared_tokens
    )


def _shared_context_tokens_sufficient(
    tokens: set[str],
    *,
    token_profile: dict[str, Any] | None = None,
) -> bool:
    if len(tokens) >= 2:
        return True
    return bool(tokens) and any(
        _is_identifier_context_token(token, token_profile=token_profile)
        for token in tokens
    )


def _is_distinctive_event_token(token: str, *, token_profile: dict[str, Any] | None = None) -> bool:
    acronym_tokens = set((token_profile or {}).get("acronym_tokens") or set())
    if token in acronym_tokens:
        return True
    if any(char.isdigit() for char in token) and not _is_plain_year_token(token):
        return True
    return len(token) >= 5


def _is_identifier_context_token(
    token: str,
    *,
    token_profile: dict[str, Any] | None = None,
) -> bool:
    acronym_tokens = set((token_profile or {}).get("acronym_tokens") or set())
    if token in acronym_tokens:
        return True
    return any(char.isdigit() for char in token) and not _is_plain_year_token(token)


def _is_plain_year_token(token: str) -> bool:
    return bool(re.fullmatch(r"(?:19|20)\d{2}", token))


def _refinement_supporting_evidence(left: dict[str, Any], right: dict[str, Any]) -> list[str]:
    evidence: list[str] = []
    if _event_date_relation(left.get("event_date"), right.get("event_date")) == "CONSISTENT":
        evidence.append("event_date")
    if _subtopic_compatible(left.get("subtopic"), right.get("subtopic")):
        evidence.append("subtopic")
    return evidence


def _specific_facts_similar(
    left: str,
    right: str,
    *,
    token_profile: dict[str, Any] | None = None,
) -> bool:
    left_tokens = set(_specific_anchor_tokens(left, token_profile=token_profile))
    right_tokens = set(_specific_anchor_tokens(right, token_profile=token_profile))
    if not left_tokens or not right_tokens:
        return False
    if left_tokens & right_tokens:
        return True
    left_compact = "".join(left_tokens)
    right_compact = "".join(right_tokens)
    return len(left_compact) >= 5 and len(right_compact) >= 5 and (
        left_compact in right_compact or right_compact in left_compact
    )


def _specific_locations_similar(
    left: str,
    right: str,
    *,
    token_profile: dict[str, Any] | None = None,
) -> bool:
    left_tokens = set(_specific_anchor_tokens(left, token_profile=token_profile))
    right_tokens = set(_specific_anchor_tokens(right, token_profile=token_profile))
    if not left_tokens or not right_tokens:
        return False
    shared_tokens = left_tokens & right_tokens
    if not shared_tokens:
        left_compact = "".join(left_tokens)
        right_compact = "".join(right_tokens)
        return len(left_compact) >= 5 and len(right_compact) >= 5 and (
            left_compact in right_compact or right_compact in left_compact
        )
    left_all_tokens = set(_fact_tokens(left))
    right_all_tokens = set(_fact_tokens(right))
    overlap = len(shared_tokens) / max(1, min(len(left_all_tokens), len(right_all_tokens)))
    if overlap < 0.8:
        return False
    if len(shared_tokens) >= 2:
        return True
    token = next(iter(shared_tokens))
    cluster_size = int((token_profile or {}).get("cluster_size") or 0)
    document_frequency = dict((token_profile or {}).get("document_frequency") or {})
    df = int(document_frequency.get(token) or 0)
    frequency_ratio = (df / cluster_size) if cluster_size > 0 else 0.0
    return cluster_size == 0 or frequency_ratio < 0.5


def _refinement_token_profile(members: list[dict[str, Any]]) -> dict[str, Any]:
    document_frequency: dict[str, int] = {}
    source_fields: dict[str, set[str]] = {}
    acronym_tokens: set[str] = set()
    for member in members:
        member_tokens: set[str] = set()
        for field in ("main_event", "main_entity", "location"):
            acronym_tokens.update(_raw_acronym_tokens(member.get(field)))
            for token in _fact_tokens(member.get(field)):
                member_tokens.add(token)
                source_fields.setdefault(token, set()).add(field)
        acronym_tokens.update(_raw_acronym_tokens(member.get("caption_clean")))
        for token in member_tokens:
            document_frequency[token] = document_frequency.get(token, 0) + 1
    return {
        "cluster_size": len(members),
        "document_frequency": document_frequency,
        "source_fields": source_fields,
        "acronym_tokens": acronym_tokens,
    }


def _specific_anchor_tokens(value: Any, *, token_profile: dict[str, Any] | None = None) -> list[str]:
    acronym_tokens = set((token_profile or {}).get("acronym_tokens") or _raw_acronym_tokens(value))
    return [
        token
        for token in _fact_tokens(value)
        if _is_specific_anchor_token(token, token_profile=token_profile, acronym_tokens=acronym_tokens)
    ]


def _is_specific_anchor_token(
    token: str,
    *,
    token_profile: dict[str, Any] | None = None,
    acronym_tokens: set[str] | None = None,
) -> bool:
    if token in (acronym_tokens or set()):
        return True
    if len(token) < 4:
        return False
    cluster_size = int((token_profile or {}).get("cluster_size") or 0)
    document_frequency = dict((token_profile or {}).get("document_frequency") or {})
    source_fields = dict((token_profile or {}).get("source_fields") or {})
    df = int(document_frequency.get(token) or 0)
    frequency_ratio = (df / cluster_size) if cluster_size > 0 else 0.0
    fields = set(source_fields.get(token) or [])
    appears_in_structured_field = bool(fields & {"main_entity", "location"})
    rare_in_cluster = cluster_size == 0 or df <= max(1, math.ceil(cluster_size * 0.5))
    very_common_in_cluster = cluster_size > 0 and frequency_ratio >= 0.75
    if very_common_in_cluster and not appears_in_structured_field:
        return False
    if any(char.isdigit() for char in token):
        return True
    if appears_in_structured_field and rare_in_cluster:
        return True
    if len(token) >= 7 and rare_in_cluster:
        return True
    return False


def _raw_named_anchor_tokens(value: Any) -> set[str]:
    if value is None:
        return set()
    raw = str(value)
    tokens = _raw_acronym_tokens(raw)
    for phrase in re.findall(r"\b(?:[A-Z][A-Za-z0-9]*(?:\s+|$)){2,}", raw):
        tokens.update(token for token in _fact_tokens(phrase) if len(token) >= 4)
    return tokens


def _raw_acronym_tokens(value: Any) -> set[str]:
    if value is None:
        return set()
    return {
        token.lower()
        for token in re.findall(r"\b[A-Z0-9]{2,}\b", str(value))
        if any(char.isalpha() for char in token)
    }


def _refined_cluster_from_members(
    cluster: IssueCluster,
    members: list[dict[str, Any]],
    *,
    index: int,
    group_count: int,
) -> IssueCluster:
    vectors = [member["embedding"] for member in members]
    metrics = _cluster_quality_metrics(vectors)
    centroid = _centroid(vectors)
    representatives = _representative_members(members, centroid)
    window_start = cluster.window_start or datetime.now(UTC)
    window_end = cluster.window_end or window_start
    label = int(sha1(f"{cluster.cluster_id}:{index}".encode("utf-8")).hexdigest()[:6], 16)
    return replace(
        cluster,
        cluster_id=_build_cluster_id(
            topic=cluster.primary_topic,
            subtopic=_dominant_subtopic(members),
            window_start=window_start,
            window_end=window_end,
            label=label,
            members=members,
        ),
        subtopic=_dominant_subtopic(members),
        members=members,
        centroid=centroid,
        cohesion=metrics["mean_pairwise_similarity"],
        mean_pairwise_similarity=metrics["mean_pairwise_similarity"],
        min_pairwise_similarity=metrics["min_pairwise_similarity"],
        p10_pairwise_similarity=metrics["p10_pairwise_similarity"],
        cluster_diameter=metrics["cluster_diameter"],
        detected_subcluster_count=max(cluster.detected_subcluster_count, group_count),
        representative_content_ids=[int(item["id"]) for item in representatives],
        subtopic_distribution=_subtopic_distribution(members),
        subtopic_consistency_ratio=_subtopic_consistency_ratio(members),
    )


def _split_cluster_with_agglomerative(
    *,
    topic: str,
    subtopic: str | None,
    label: int,
    members: list[dict[str, Any]],
    window_start: datetime,
    window_end: datetime,
) -> list[list[dict[str, Any]]]:
    if len(members) < settings.issue_detection_cluster_min_contents:
        return [members]
    try:
        import numpy as np
        from sklearn.cluster import AgglomerativeClustering
    except ImportError:
        return [members]

    matrix = np.array([member["embedding"] for member in members], dtype="float64")
    similarity = matrix @ matrix.T
    distance = 1.0 - similarity
    try:
        clusterer = AgglomerativeClustering(
            n_clusters=None,
            metric="precomputed",
            linkage="average",
            distance_threshold=settings.issue_detection_subcluster_distance_threshold,
        )
    except TypeError:
        clusterer = AgglomerativeClustering(
            n_clusters=None,
            affinity="precomputed",
            linkage="average",
            distance_threshold=settings.issue_detection_subcluster_distance_threshold,
        )
    labels = clusterer.fit_predict(distance)
    grouped: dict[int, list[dict[str, Any]]] = {}
    for member, sublabel in zip(members, labels, strict=True):
        grouped.setdefault(int(sublabel), []).append(member)
    strong = [
        group
        for group in grouped.values()
        if len(group) >= settings.issue_detection_subcluster_min_contents
    ]
    logger.warning(
        "Issue detection subcluster validation: topic=%s subtopic=%s label=%s window=%s..%s candidates=%s detected_subclusters=%s strong_subclusters=%s",
        topic,
        subtopic,
        label,
        window_start.isoformat(),
        window_end.isoformat(),
        len(members),
        len(grouped),
        [len(group) for group in strong],
    )
    return strong if len(strong) > 1 else [members]


def _build_cluster_windows(
    *,
    now: datetime,
    range_days: int,
    window_days: int,
    step_days: int,
) -> list[tuple[datetime, datetime]]:
    effective_end = now
    earliest_start = effective_end - timedelta(days=range_days)
    cursor = effective_end - timedelta(days=window_days)
    windows: list[tuple[datetime, datetime]] = []
    while cursor >= earliest_start:
        windows.append((cursor, cursor + timedelta(days=window_days)))
        cursor -= timedelta(days=step_days)
    if not windows:
        windows.append((earliest_start, effective_end))
    return sorted(windows, key=lambda item: item[0])


def _build_cluster_id(
    *,
    topic: str,
    subtopic: str | None,
    window_start: datetime,
    window_end: datetime,
    label: int,
    members: list[dict[str, Any]],
) -> str:
    raw = "|".join(
        [
            settings.issue_detection_assignment_version,
            topic,
            subtopic or "NONE",
            window_start.strftime("%Y%m%d"),
            window_end.strftime("%Y%m%d"),
            str(label),
            _ids_hash(members),
        ]
    )
    digest = sha1(raw.encode("utf-8")).hexdigest()[:12]
    topic_part = _safe_index_name(topic)[:18] or "TOPIC"
    subtopic_part = _safe_index_name(subtopic or "NONE")[:18] or "NONE"
    return f"{settings.issue_detection_assignment_version}:{topic_part}:{subtopic_part}:{label}:{digest}"[:80]


def _coerce_datetime_utc(value: Any) -> datetime | None:
    if value is None:
        return None
    if not isinstance(value, datetime):
        raise IssueDetectionError(f"Nilai datetime issue detection tidak valid: {value!r}")
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


def _group_key(topic: str, window_start: datetime, window_end: datetime) -> str:
    return "|".join(
        [
            topic,
            window_start.isoformat(),
            window_end.isoformat(),
        ]
    )


def _parse_group_key(value: str) -> tuple[str, datetime, datetime]:
    topic, raw_start, raw_end = value.split("|", 2)
    return (
        topic,
        datetime.fromisoformat(raw_start),
        datetime.fromisoformat(raw_end),
    )


def _exclude_low_membership_members(
    members: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    valid: list[dict[str, Any]] = []
    excluded: list[dict[str, Any]] = []
    for member in members:
        probability = member.get("cluster_probability")
        if probability is not None and float(probability) < settings.issue_detection_membership_probability_threshold:
            excluded.append(member)
            continue
        valid.append(member)
    return valid, excluded


def _refine_cluster_members_by_event_metadata(
    members: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    profile = _cluster_event_metadata_from_members(members)
    if not any(profile.values()):
        return members, []

    issue_facts = {
        "normalized_text": "",
        "location": _normalize_fact_text(profile.get("location")),
        "event_date": _normalize_event_date(profile.get("event_date")),
        "main_entity": _normalize_fact_text(profile.get("main_entity")),
        "event_type": "",
        "event_tokens": [],
    }
    valid: list[dict[str, Any]] = []
    excluded: list[dict[str, Any]] = []
    for member in members:
        consistency = _check_event_consistency(
            _extract_event_facts(
                caption=str(member.get("caption_clean") or ""),
                published_at=member.get("published_at"),
                main_entity=member.get("main_entity"),
                location=member.get("location"),
                event_date=member.get("event_date"),
            ),
            issue_facts,
        )
        if consistency["status"] == "INCONSISTENT":
            item = dict(member)
            item["metadata_consistency_reasons"] = consistency["reasons"]
            excluded.append(item)
            continue
        valid.append(member)

    if len(valid) < settings.issue_detection_cluster_min_contents:
        return members, []
    return valid, excluded


def _canonical_issue_representation_text(issue_metadata: dict[str, Any]) -> str:
    lines = [
        str(issue_metadata.get("issue_name") or "").strip(),
        str(issue_metadata.get("canonical_event_summary") or "").strip(),
    ]
    event_type = str(issue_metadata.get("event_type") or "").strip()
    main_entity = str(issue_metadata.get("main_entity") or "").strip()
    location = str(issue_metadata.get("location") or "").strip()
    event_date = str(issue_metadata.get("event_date") or "").strip()
    compact = ", ".join(value for value in [event_type, main_entity, location, event_date] if value)
    if compact:
        lines.append(compact)
    return "\n".join(line for line in lines if line)


def _score_cluster_members_against_issue(
    cluster: IssueCluster,
    representation_embedding: list[float],
    *,
    issue_metadata: dict[str, Any],
    similarity_source: str = "NEW_ISSUE_CANONICAL_REPRESENTATION",
    assignment_reason_prefix: str | None = None,
) -> list[dict[str, Any]]:
    results: list[dict[str, Any]] = []
    issue_facts = _issue_facts(issue_metadata)
    for member in cluster.members:
        semantic_similarity = _cosine(member["embedding"], representation_embedding)
        content_facts = _extract_event_facts(
            caption=str(member.get("caption_clean") or ""),
            published_at=member.get("published_at"),
            main_event=member.get("main_event"),
            main_entity=member.get("main_entity"),
            location=member.get("location"),
            event_date=member.get("event_date"),
        )
        consistency = _check_event_consistency(
            content_facts,
            issue_facts,
        )
        shared_case_anchors = _sanitize_shared_case_anchors(
            _shared_case_anchors(content_facts, issue_facts),
            consistency["reasons"],
        )
        assignment_reason = "below_threshold"
        if (
            semantic_similarity >= settings.issue_detection_assignment_threshold
            and consistency["status"] in {"CONSISTENT", "UNKNOWN"}
        ):
            relation_type = "CORE_EVENT"
            status = "ASSIGNED"
            assignment_reason = "similarity_above_threshold_no_conflict"
        elif (
            semantic_similarity >= settings.issue_detection_member_borderline_threshold
            and consistency["status"] in {"CONSISTENT", "UNKNOWN", "PARTIAL"}
            and shared_case_anchors
        ):
            relation_type = "RELATED_UPDATE"
            status = "ASSIGNED"
            assignment_reason = "borderline_similarity_shared_case_anchor"
        elif semantic_similarity >= settings.issue_detection_member_borderline_threshold:
            relation_type = "LOW_CONFIDENCE"
            status = "LOW_CONFIDENCE"
            assignment_reason = "borderline_similarity_without_case_anchor"
        else:
            relation_type = "REJECTED"
            status = "PENDING"
        stored_assignment_reason = (
            f"{assignment_reason_prefix}:{assignment_reason}" if assignment_reason_prefix else assignment_reason
        )
        consistency_reason = ",".join(consistency["reasons"]) if consistency["reasons"] else ""
        logger.warning(
            "Issue detection issue member scored: cluster_id=%s content_id=%s similarity=%.4f relation_type=%s shared_case_anchors=%s assignment_status=%s assignment_reason=%s",
            cluster.cluster_id,
            int(member["id"]),
            semantic_similarity,
            relation_type,
            shared_case_anchors,
            status,
            stored_assignment_reason if not consistency_reason else f"{stored_assignment_reason}:{consistency_reason}",
        )
        results.append(
            {
                "id": int(member["id"]),
                "assignment_status": status,
                "similarity": float(semantic_similarity),
                "similarity_source": similarity_source,
                "event_consistency_status": consistency["status"],
                "event_consistency_reasons": consistency["reasons"],
                "relation_type": relation_type,
                "shared_case_anchors": shared_case_anchors,
                "assignment_reason": stored_assignment_reason,
                "cluster_probability": member.get("cluster_probability"),
                "cluster_outlier_score": member.get("cluster_outlier_score"),
            }
        )
    return results


def _representative_count(member_count: int) -> int:
    if member_count <= 5:
        return member_count
    if member_count <= 15:
        return min(5, member_count)
    return min(settings.issue_detection_representative_max, member_count)


def _select_issue_metadata_representatives(cluster: IssueCluster) -> list[dict[str, Any]]:
    target = _representative_count(len(cluster.members))
    if target <= 0:
        return []
    selected: list[dict[str, Any]] = []

    def add(member: dict[str, Any] | None) -> None:
        if member is None:
            return
        member_id = int(member["id"])
        if any(int(item["id"]) == member_id for item in selected):
            return
        selected.append(member)

    centroid_ranked = _representative_members(cluster.members, cluster.centroid)
    add(centroid_ranked[0] if centroid_ranked else None)
    informative = sorted(
        cluster.members,
        key=lambda item: _caption_information_score(str(item.get("caption_clean") or "")),
        reverse=True,
    )
    add(informative[0] if informative else None)

    for entity in _top_member_facts(cluster.members, "main_entity", limit=3):
        add(
            max(
                (member for member in cluster.members if _facts_similar(str(member.get("main_entity") or ""), entity)),
                key=lambda item: _caption_information_score(str(item.get("caption_clean") or "")),
                default=None,
            )
        )

    progression_member = max(
        (member for member in cluster.members if _has_continuation_context(str(member.get("caption_clean") or ""))),
        key=lambda item: _caption_information_score(str(item.get("caption_clean") or "")),
        default=None,
    )
    add(progression_member)

    boundary_member = min(
        cluster.members,
        key=lambda item: (
            float(item.get("cluster_probability") if item.get("cluster_probability") is not None else 1.0),
            _cosine(item["embedding"], cluster.centroid),
        ),
        default=None,
    )
    add(boundary_member)

    for member in centroid_ranked + informative:
        if len(selected) >= target:
            break
        add(member)
    return selected[:target]


def _build_issue_metadata_caption_payload(
    representatives: list[dict[str, Any]],
    *,
    token_budget: int,
) -> list[dict[str, Any]]:
    payload: list[dict[str, Any]] = []
    remaining_tokens = token_budget
    for item in representatives:
        if remaining_tokens <= 0:
            break
        max_tokens = max(1, min(remaining_tokens, settings.issue_detection_caption_max_chars // 3))
        caption = _caption_excerpt(
            str(item.get("caption_clean") or ""),
            max_chars=settings.issue_detection_caption_max_chars,
            max_tokens=max_tokens,
            anchors=[
                item.get("main_entity"),
                item.get("location"),
                _normalize_event_date(item.get("event_date")),
                item.get("primary_topic"),
                item.get("subtopic"),
            ],
        )
        if not caption:
            continue
        remaining_tokens -= _estimate_tokens(caption)
        payload.append(
            {
                "id": item["id"],
                "caption": caption,
                "main_entity": item.get("main_entity"),
                "location": item.get("location"),
                "event_date": _normalize_event_date(item.get("event_date")),
            }
        )
    return payload


def _build_cluster_profile(cluster: IssueCluster) -> dict[str, Any]:
    dates = [
        value
        for value in (_normalize_event_date(member.get("event_date")) for member in cluster.members)
        if value
    ]
    profile = {
        "topic": cluster.primary_topic,
        "subtopic": cluster.subtopic,
        "cluster_size": len(cluster.members),
        "main_entities": _top_member_facts(cluster.members, "main_entity", limit=10),
        "locations": _top_member_facts(cluster.members, "location", limit=5),
        "event_date_range": {
            "start": min(dates) if dates else None,
            "end": max(dates) if dates else None,
        },
    }
    while _estimate_tokens(json.dumps(profile, ensure_ascii=False)) > settings.issue_detection_cluster_profile_max_tokens:
        if len(profile["main_entities"]) > 1:
            profile["main_entities"] = profile["main_entities"][:-1]
            continue
        if len(profile["locations"]) > 1:
            profile["locations"] = profile["locations"][:-1]
            continue
        break
    return profile


def _caption_excerpt(text: str, *, max_chars: int, max_tokens: int, anchors: list[Any]) -> str:
    normalized = " ".join(text.split())
    if not normalized:
        return ""
    sentences = _split_sentences(normalized)
    anchor_tokens = set()
    for anchor in anchors:
        anchor_tokens.update(_fact_tokens(anchor))
    priority_terms = anchor_tokens | {
        "korban",
        "pelaku",
        "tersangka",
        "institusi",
        "polisi",
        "kpk",
        "kejaksaan",
        "bantahan",
        "konferensi",
        "penggeledahan",
        "penetapan",
        "penyelidikan",
        "evakuasi",
        "update",
        "perkembangan",
    }
    ranked = sorted(
        enumerate(sentences),
        key=lambda pair: (
            len(set(_fact_tokens(pair[1])) & priority_terms),
            _caption_information_score(pair[1]),
            -pair[0],
        ),
        reverse=True,
    )
    selected_indices: list[int] = []
    current = ""
    for index, sentence in ranked:
        candidate_indices = sorted([*selected_indices, index])
        candidate = " ".join(sentences[item] for item in candidate_indices)
        if len(candidate) > max_chars or _estimate_tokens(candidate) > max_tokens:
            continue
        selected_indices = candidate_indices
        current = candidate
    if not current:
        current = sentences[0][:max_chars].rsplit(" ", 1)[0].strip() or sentences[0][:max_chars].strip()
    return _limit_text_tokens(current[:max_chars].strip(), max_tokens)


def _split_sentences(text: str) -> list[str]:
    sentences = [item.strip() for item in re.split(r"(?<=[.!?])\s+", text) if item.strip()]
    return sentences or [text.strip()]


def _generate_issue_metadata_with_retries(
    cluster: IssueCluster,
    *,
    client: LlmClient,
    job_id: Any | None = None,
    failure_reasons: list[str] | None = None,
) -> dict[str, Any] | None:
    normal_max_tokens = _issue_detection_llm_normal_max_tokens()
    attempts: list[dict[str, Any]] = [
        {
            "request_mode": "generate",
            "attempt_mode": "normal",
            "max_tokens": normal_max_tokens,
            "retry_prompt": None,
        }
    ]
    json_retry_count = 0
    normal_retry_used = False
    recovery_used = False
    last_raw_content: str | None = None
    last_error_kind: str | None = None
    attempt_index = 0
    while attempt_index < len(attempts):
        attempt = attempts[attempt_index]
        attempt_index += 1
        try:
            return _generate_issue_metadata(
                cluster,
                client=client,
                job_id=job_id,
                attempt=attempt_index,
                max_tokens=int(attempt["max_tokens"]),
                attempt_mode=str(attempt["attempt_mode"]),
                retry_prompt=attempt.get("retry_prompt"),
            )
        except (IssueDetectionError, LlmClientError) as exc:
            finish_reason = getattr(exc, "finish_reason", None)
            content_is_empty = bool(getattr(exc, "content_is_empty", False))
            reasoning_only = bool(getattr(exc, "reasoning_only", False))
            last_raw_content = getattr(exc, "raw_content", None) or getattr(exc, "content", None) or last_raw_content
            last_error_kind = _issue_metadata_error_kind(exc)
            should_retry = False
            next_retry_strategy: str | None = None
            if _should_use_issue_detection_budget_recovery(
                last_error_kind,
                attempt_mode=str(attempt["attempt_mode"]),
                recovery_used=recovery_used,
            ):
                recovery_used = True
                attempts = attempts[:attempt_index] + [
                    {
                        "request_mode": "generate",
                        "attempt_mode": "budget_recovery",
                        "max_tokens": _issue_detection_llm_recovery_max_tokens(),
                        "retry_prompt": None,
                    }
                ]
                should_retry = True
                next_retry_strategy = "larger_output_budget"
            elif (
                not normal_retry_used
                and str(attempt["attempt_mode"]) == "normal"
                and last_error_kind in {"provider_timeout", "provider_transient_error"}
            ):
                normal_retry_used = True
                attempts = attempts[:attempt_index] + [
                    {
                        "request_mode": "generate",
                        "attempt_mode": "normal",
                        "max_tokens": normal_max_tokens,
                        "retry_prompt": None,
                    }
                ]
                should_retry = True
                next_retry_strategy = "normal_retry"
            elif (
                str(attempt["attempt_mode"]) == "normal"
                and json_retry_count < settings.issue_detection_max_retries
                and _should_retry_issue_metadata_attempt(exc, attempt_mode=str(attempt["request_mode"]))
            ):
                json_retry_count += 1
                attempts = attempts[:attempt_index] + [
                    {
                        "request_mode": "generate_retry",
                        "attempt_mode": "normal",
                        "max_tokens": normal_max_tokens,
                        "retry_prompt": ISSUE_METADATA_RETRY_SAME_REQUEST_PROMPT,
                    }
                ]
                should_retry = True
                next_retry_strategy = "json_retry"
            logged_error_kind = _issue_detection_terminal_error_kind(
                last_error_kind,
                attempt_mode=str(attempt["attempt_mode"]),
            )
            token_counts = _llm_error_token_counts(exc)
            logger.warning(
                "Issue detection LLM attempt failed: task_type=issue_generation cluster_id=%s attempt=%s attempt_mode=%s request_mode=%s provider=%s model=%s error_kind=%s max_attempts=%s max_tokens=%s prompt_tokens=%s completion_tokens=%s finish_reason=%s content_empty=%s reasoning_only=%s will_retry=%s next_retry_strategy=%s error=%s raw=%r",
                cluster.cluster_id,
                attempt_index,
                attempt["attempt_mode"],
                attempt["request_mode"],
                getattr(getattr(client, "config", None), "provider", None),
                getattr(getattr(client, "config", None), "model", None),
                logged_error_kind,
                len(attempts),
                attempt["max_tokens"],
                token_counts["input_token_count"],
                token_counts["output_token_count"],
                finish_reason,
                content_is_empty,
                reasoning_only,
                should_retry,
                next_retry_strategy,
                exc,
                _truncate_raw_content(last_raw_content),
                exc_info=not should_retry and logged_error_kind not in _KNOWN_LLM_ATTEMPT_ERROR_KINDS,
            )
            if not should_retry:
                if failure_reasons is not None:
                    failure_reasons.append(logged_error_kind)
                return None
            time.sleep(0.25 * (2 ** (attempt_index - 1)))
    if failure_reasons is not None and last_error_kind:
        failure_reasons.append(last_error_kind)
    return None


def _generate_issue_metadata(
    cluster: IssueCluster,
    *,
    client: LlmClient,
    job_id: Any | None = None,
    attempt: int,
    max_tokens: int,
    attempt_mode: str,
    retry_prompt: str | None = None,
) -> dict[str, Any]:
    representatives = _select_issue_metadata_representatives(cluster)
    caption_budget = settings.issue_detection_total_caption_max_tokens
    payload = {
        "primary_topic": cluster.primary_topic,
        "subtopic": cluster.subtopic,
        "cluster_size": len(cluster.members),
        "cluster_profile": _build_cluster_profile(cluster),
        "cohesion": round(cluster.cohesion, 4),
        "mean_pairwise_similarity": round(cluster.mean_pairwise_similarity, 4),
        "p10_pairwise_similarity": round(cluster.p10_pairwise_similarity, 4),
        "cluster_diameter": round(cluster.cluster_diameter, 4),
        "captions": _build_issue_metadata_caption_payload(representatives, token_budget=caption_budget),
    }
    return _request_issue_metadata(
        cluster=cluster,
        client=client,
        job_id=job_id,
        attempt=attempt,
        max_tokens=max_tokens,
        attempt_mode=attempt_mode,
        messages=[
            ChatMessage(
                role="system",
                content=(
                    f"{PROMPT_PATH.read_text(encoding='utf-8').strip()}\n{retry_prompt}"
                    if retry_prompt
                    else PROMPT_PATH.read_text(encoding="utf-8").strip()
                ),
            ),
            ChatMessage(role="user", content=json.dumps(payload, ensure_ascii=False)),
        ],
    )


def _repair_issue_metadata(
    cluster: IssueCluster,
    *,
    client: LlmClient,
    job_id: Any | None = None,
    attempt: int,
    max_tokens: int,
    attempt_mode: str,
    raw_content: str,
    error_kind: str,
) -> dict[str, Any]:
    return _request_issue_metadata(
        cluster=cluster,
        client=client,
        job_id=job_id,
        attempt=attempt,
        max_tokens=max_tokens,
        attempt_mode=attempt_mode,
        messages=[
            ChatMessage(role="system", content=ISSUE_METADATA_REPAIR_SYSTEM_PROMPT),
            ChatMessage(
                role="user",
                content=json.dumps(
                    {
                        "task": "repair_issue_metadata_json",
                        "error_kind": error_kind,
                        "raw_output_excerpt": _compact_repair_raw_content(raw_content),
                        "required_keys": "issue_name,issue_scope,is_valid_issue,is_single_event,event_type,canonical_event_summary,reason",
                    },
                    ensure_ascii=False,
                ),
            ),
        ],
    )


def _request_issue_metadata(
    *,
    cluster: IssueCluster,
    client: LlmClient,
    job_id: Any | None,
    attempt: int,
    max_tokens: int,
    attempt_mode: str,
    messages: list[ChatMessage],
) -> dict[str, Any]:
    provider_options = _issue_detection_provider_options()
    response_format = {"type": "json_object"}
    logger.warning(
        "Issue detection LLM request options: task_type=issue_generation cluster_id=%s attempt=%s attempt_mode=%s provider=%s model=%s max_tokens=%s reasoning_enabled=%s reasoning_disable_mode=%s provider_options=%s response_format=%s",
        cluster.cluster_id,
        attempt,
        attempt_mode,
        getattr(getattr(client, "config", None), "provider", None),
        getattr(getattr(client, "config", None), "model", None),
        max_tokens,
        settings.issue_detection_reasoning_enabled,
        settings.issue_detection_reasoning_disable_mode,
        provider_options,
        response_format,
    )
    result = client.chat_completion(
        [
            *messages,
        ],
        max_tokens=max_tokens,
        temperature=0,
        response_format=response_format,
        provider_options=provider_options,
    )
    token_counts = _extract_token_counts(result.raw)
    finish_reason = _extract_finish_reason(result.raw)
    reasoning_tokens = _extract_reasoning_tokens(result.raw)
    content_is_empty = not bool((result.content or "").strip())
    add_issue_detection_job_tokens(
        job_id=job_id,
        input_token_count=token_counts["input_token_count"],
        output_token_count=token_counts["output_token_count"],
    )
    logger.warning(
        "Issue detection LLM response: task_type=issue_generation cluster_id=%s attempt=%s attempt_mode=%s provider=%s model=%s max_tokens=%s prompt_tokens=%s completion_tokens=%s reasoning_tokens=%s finish_reason=%s content_empty=%s reasoning_only=%s error_kind=%s will_retry=%s next_retry_strategy=%s raw=%r",
        cluster.cluster_id,
        attempt,
        attempt_mode,
        getattr(getattr(client, "config", None), "provider", None),
        getattr(getattr(client, "config", None), "model", None),
        max_tokens,
        token_counts["input_token_count"],
        token_counts["output_token_count"],
        reasoning_tokens,
        finish_reason,
        content_is_empty,
        False,
        None,
        False,
        None,
        _truncate_raw_content(result.content),
    )
    try:
        parsed = _parse_issue_metadata(result.content)
        if finish_reason == "length":
            error = IssueDetectionError("Output LLM issue detection terpotong karena finish_reason=length.")
            setattr(error, "finish_reason", finish_reason)
            setattr(error, "content_is_empty", content_is_empty)
            setattr(error, "reasoning_only", False)
            setattr(error, "raw_content", result.content)
            setattr(error, "token_counts", token_counts)
            raise error
        return parsed
    except IssueDetectionError as exc:
        setattr(exc, "finish_reason", finish_reason)
        setattr(exc, "content_is_empty", content_is_empty)
        setattr(exc, "reasoning_only", False)
        setattr(exc, "raw_content", result.content)
        setattr(exc, "token_counts", token_counts)
        raise


def _parse_issue_metadata(text: str | None) -> dict[str, Any]:
    stripped = _normalize_issue_metadata_json(text)
    if not stripped:
        raise IssueDetectionError("Output LLM issue detection kosong.")
    try:
        data = json.loads(stripped)
    except json.JSONDecodeError as exc:
        raise IssueDetectionError(
            f"Output LLM issue detection bukan JSON valid. raw={_raw_output_snippet(text)}"
        ) from exc
    required = {
        "issue_name",
        "issue_scope",
        "is_valid_issue",
        "is_single_event",
        "event_type",
        "canonical_event_summary",
    }
    if not isinstance(data, dict):
        raise IssueDetectionError(
            f"Output LLM issue detection harus JSON object. raw={_raw_output_snippet(text)}"
        )
    if not required.issubset(data):
        raise IssueDetectionError("Output LLM issue detection tidak lengkap.")
    is_valid = bool(data["is_valid_issue"])
    is_single_event = bool(data.get("is_single_event"))
    issue_name = str(data.get("issue_name") or "").strip()[:180]
    raw_scope = data.get("issue_scope")
    issue_scope = str(raw_scope or "").strip().upper() if raw_scope is not None else ""
    event_type = str(data.get("event_type") or "").strip()[:80]
    main_entity = str(data.get("main_entity") or "").strip()[:180]
    location = str(data.get("location") or "").strip()[:180]
    canonical_event_summary = str(data.get("canonical_event_summary") or "").strip()[:300]
    event_date = _normalize_event_date(data.get("event_date"))
    if is_valid:
        if not issue_name:
            raise IssueDetectionError("issue_name output LLM kosong.")
        if issue_scope not in VALID_ISSUE_SCOPES:
            raise IssueDetectionError("issue_scope output LLM tidak valid.")
        if not canonical_event_summary:
            raise IssueDetectionError("canonical_event_summary output LLM kosong.")
    else:
        issue_name = ""
        canonical_event_summary = ""
        event_type = ""
        main_entity = ""
        location = ""
        event_date = None
        issue_scope = issue_scope if issue_scope in VALID_ISSUE_SCOPES else ""
    return {
        "issue_name": issue_name,
        "issue_scope": _normalize_issue_scope(issue_scope),
        "is_valid_issue": is_valid,
        "is_single_event": is_single_event,
        "event_type": event_type,
        "main_entity": main_entity,
        "location": location,
        "event_date": event_date,
        "canonical_event_summary": canonical_event_summary,
        "reason": str(data.get("reason") or "").strip()[:150],
    }


def _normalize_issue_scope(value: str) -> str:
    if value == "SPECIFIC":
        return "SPECIFIC_EVENT"
    if value == "GENERAL":
        return "GENERAL_ISSUE"
    return value


def _cluster_event_metadata(cluster: IssueCluster) -> dict[str, Any]:
    return _cluster_event_metadata_from_members(cluster.members)


def _cluster_event_metadata_from_members(members: list[dict[str, Any]]) -> dict[str, Any]:
    return {
        "main_entity": _dominant_member_fact(members, "main_entity"),
        "location": _dominant_member_fact(members, "location"),
        "event_date": _dominant_member_fact(members, "event_date", normalize_date=True),
    }


def _dominant_member_fact(members: list[dict[str, Any]], field: str, *, normalize_date: bool = False) -> str | None:
    counts: dict[str, dict[str, Any]] = {}
    for member in members:
        value = _normalize_event_date(member.get(field)) if normalize_date else _normalize_fact_text(member.get(field))
        if not value:
            continue
        label = value if normalize_date else str(member.get(field) or "").strip()
        if not label:
            label = value
        entry = counts.setdefault(value, {"label": label, "count": 0})
        entry["count"] += 1
    if not counts:
        return None
    winner = max(counts.values(), key=lambda item: int(item["count"]))
    return str(winner["label"])[:180]


def _top_member_facts(members: list[dict[str, Any]], field: str, *, limit: int) -> list[str]:
    counts: dict[str, dict[str, Any]] = {}
    for member in members:
        value = _normalize_event_date(member.get(field)) if field == "event_date" else _normalize_fact_text(member.get(field))
        if not value:
            continue
        label = value if field == "event_date" else str(member.get(field) or "").strip()
        entry = counts.setdefault(value, {"label": label, "count": 0})
        entry["count"] += 1
    ordered = sorted(counts.values(), key=lambda item: int(item["count"]), reverse=True)
    return [str(item["label"])[:180] for item in ordered[:limit]]


def _fact_values(facts: dict[str, Any], primary_key: str, collection_key: str) -> list[str]:
    values: list[str] = []
    primary_value = _normalize_fact_text(facts.get(primary_key))
    if primary_value:
        values.append(primary_value)
    for item in facts.get(collection_key) or []:
        normalized = _normalize_fact_text(item)
        if normalized:
            values.append(normalized)
    return list(dict.fromkeys(values))


def _facts_overlap(left_values: list[str], right_values: list[str]) -> bool:
    return any(_facts_similar(left, right) for left in left_values for right in right_values)


def _related_entities_overlap(left_facts: dict[str, Any], right_facts: dict[str, Any]) -> bool:
    left_entities = _fact_values(left_facts, "main_entity", "related_entities")
    right_entities = _fact_values(right_facts, "main_entity", "related_entities")
    left_related = _fact_values(
        {"related_entities": left_facts.get("related_entities") or []},
        "missing",
        "related_entities",
    )
    right_related = _fact_values(
        {"related_entities": right_facts.get("related_entities") or []},
        "missing",
        "related_entities",
    )
    return _facts_overlap(left_related, right_entities) or _facts_overlap(left_entities, right_related)


def _event_token_overlap(left_tokens: set[str], right_tokens: set[str]) -> tuple[int, float]:
    if not left_tokens or not right_tokens:
        return 0, 0.0
    overlap_count = len(left_tokens & right_tokens)
    overlap_ratio = overlap_count / max(1, min(len(left_tokens), len(right_tokens)))
    return overlap_count, overlap_ratio


def _append_anchor(anchors: list[str], anchor: str) -> None:
    if anchor not in anchors:
        anchors.append(anchor)


def _identifying_details_overlap(left_facts: dict[str, Any], right_facts: dict[str, Any]) -> bool:
    left_details = set(left_facts.get("identifying_details") or [])
    right_details = set(right_facts.get("identifying_details") or [])
    return bool(left_details and right_details and left_details & right_details)


def _event_type_token_set(value: Any) -> set[str]:
    generic_tokens = {
        "dugaan",
        "kasus",
        "perkara",
        "terkait",
        "update",
        "perkembangan",
        "kejadian",
        "peristiwa",
        "insiden",
        "laporan",
        "akibat",
    }
    tokens = {token for token in _fact_tokens(value) if token not in generic_tokens}
    return tokens


def _event_type_anchor_present(left_facts: dict[str, Any], right_facts: dict[str, Any]) -> bool:
    left_type_tokens = _event_type_token_set(left_facts.get("event_type"))
    right_type_tokens = _event_type_token_set(right_facts.get("event_type"))
    left_tokens = set(left_facts.get("event_tokens") or [])
    right_tokens = set(right_facts.get("event_tokens") or [])
    if left_type_tokens and right_type_tokens and left_type_tokens & right_type_tokens:
        return True
    return bool(
        (left_type_tokens and right_tokens and left_type_tokens & right_tokens)
        or (right_type_tokens and left_tokens and right_type_tokens & left_tokens)
    )


def _shared_case_anchors(content_facts: dict[str, Any], issue_facts: dict[str, Any]) -> list[str]:
    anchors: list[str] = []
    content_entities = _fact_values(content_facts, "main_entity", "related_entities")
    issue_entities = _fact_values(issue_facts, "main_entity", "related_entities")
    if content_entities and issue_entities and _facts_overlap(content_entities, issue_entities):
        _append_anchor(anchors, "entity")
    content_locations = _fact_values(content_facts, "location", "locations")
    issue_locations = _fact_values(issue_facts, "location", "locations")
    if content_locations and issue_locations and _facts_overlap(content_locations, issue_locations):
        _append_anchor(anchors, "location")
    date_relation = _event_date_relation(content_facts.get("event_date"), issue_facts.get("event_date"))
    if date_relation == "UNKNOWN":
        date_relation = _event_date_range_relation(
            content_facts.get("event_date"),
            issue_facts.get("event_start_date"),
            issue_facts.get("event_end_date"),
        )
    if date_relation in {"CONSISTENT", "LOOSE"}:
        _append_anchor(anchors, "event_date")
    if _identifying_details_overlap(content_facts, issue_facts):
        _append_anchor(anchors, "identifying_detail")
    left_tokens = set(content_facts.get("event_tokens") or [])
    right_tokens = set(issue_facts.get("event_tokens") or [])
    overlap_count, overlap_ratio = _event_token_overlap(left_tokens, right_tokens)
    if overlap_count >= 2 or overlap_ratio >= 0.5:
        _append_anchor(anchors, "event_context")
    if _event_type_anchor_present(content_facts, issue_facts):
        _append_anchor(anchors, "event_type")
    return anchors


def _sanitize_shared_case_anchors(
    shared_case_anchors: list[str] | set[str],
    conflict_reasons: list[str] | set[str],
) -> list[str]:
    conflicts = set(conflict_reasons)
    sanitized: list[str] = []
    for anchor in shared_case_anchors:
        if conflicts & _CASE_ANCHOR_CONFLICTS.get(str(anchor), set()):
            continue
        if anchor not in sanitized:
            sanitized.append(str(anchor))
    return sanitized


def _compatibility_conflicts(
    conflict_reasons: list[str] | set[str],
    *,
    parent_event_compatible: bool,
) -> list[str]:
    if not parent_event_compatible:
        return list(conflict_reasons)
    return [
        str(reason)
        for reason in conflict_reasons
        if str(reason) not in _PARENT_EVENT_UPDATE_CONFLICTS
    ]


def _same_parent_event_compatible(
    left_facts: dict[str, Any],
    right_facts: dict[str, Any],
    shared_case_anchors: list[str] | set[str],
    conflict_reasons: list[str] | set[str],
) -> bool:
    conflicts = set(conflict_reasons)
    if conflicts & {"location_mismatch", "event_date_far", "identifying_detail_mismatch"}:
        return False
    anchors = set(shared_case_anchors)
    event_type_compatible = "event_type" in anchors or _event_type_anchor_present(left_facts, right_facts)
    if not event_type_compatible:
        return False
    location_compatible = "location" in anchors
    date_compatible = "event_date" in anchors
    identifying_detail_compatible = "identifying_detail" in anchors
    entity_compatible = "entity" in anchors
    context_compatible = "event_context" in anchors
    if location_compatible and date_compatible and (identifying_detail_compatible or entity_compatible or context_compatible):
        return True
    if location_compatible and identifying_detail_compatible and not conflicts & {"event_date_far"}:
        return True
    if date_compatible and identifying_detail_compatible and (entity_compatible or context_compatible):
        return True
    return False


def _merge_score_components(
    *,
    left: dict[str, Any],
    right: dict[str, Any],
    left_facts: dict[str, Any],
    right_facts: dict[str, Any],
    canonical_similarity: float,
    centroid_similarity: float,
    shared_case_anchors: list[str],
    conflict_reasons: list[str],
    parent_event_compatible: bool = False,
) -> tuple[float, dict[str, float]]:
    anchors = set(shared_case_anchors)
    conflicts = set(
        _compatibility_conflicts(
            conflict_reasons,
            parent_event_compatible=parent_event_compatible,
        )
    )
    components = {
        "semantic_similarity": (canonical_similarity * 0.40) + (centroid_similarity * 0.20),
        "canonical_similarity": canonical_similarity * 0.40,
        "centroid_similarity": centroid_similarity * 0.20,
        "entity": 0.24 if "entity" in anchors else 0.0,
        "related_entities": 0.04 if "entity" in anchors and _related_entities_overlap(left_facts, right_facts) else 0.0,
        "event_tokens": 0.12 if "event_context" in anchors else 0.0,
        "identifying_detail": 0.12 if "identifying_detail" in anchors else 0.0,
        "location": 0.10 if "location" in anchors else 0.0,
        "event_date": 0.06 if "event_date" in anchors else 0.0,
        "event_type": 0.04 if "event_type" in anchors else 0.0,
        "parent_event": 0.06 if parent_event_compatible else 0.0,
        "topic": 0.03 if left.get("primary_topic") == right.get("primary_topic") else 0.0,
        "subtopic": 0.03 if left.get("subtopic") and left.get("subtopic") == right.get("subtopic") else 0.0,
        "conflict_penalties": -sum(_MERGE_CONFLICT_PENALTIES.get(reason, 0.0) for reason in conflicts),
    }
    merge_score = sum(
        value
        for key, value in components.items()
        if key not in {"semantic_similarity", "canonical_similarity", "centroid_similarity"}
    )
    merge_score += components["semantic_similarity"]
    return max(0.0, min(1.0, merge_score)), components


def _issue_scope_pair(left: dict[str, Any], right: dict[str, Any]) -> set[str]:
    return {
        str(value or "").strip().upper()
        for value in (left.get("issue_scope"), right.get("issue_scope"))
        if str(value or "").strip()
    }


def _issue_merge_allows_case_update_conflicts(left: dict[str, Any], right: dict[str, Any]) -> bool:
    scopes = _issue_scope_pair(left, right)
    return bool(scopes) and scopes.issubset(_CASE_UPDATE_SCOPES)


def _is_event_series_specific_event_pair(left: dict[str, Any], right: dict[str, Any]) -> bool:
    return _issue_scope_pair(left, right) == {"EVENT_SERIES", _SPECIFIC_EVENT_SCOPE}


def _has_strong_same_case_evidence(
    shared_case_anchors: list[str] | set[str],
    *,
    canonical_similarity: float,
    centroid_similarity: float,
) -> bool:
    anchors = set(shared_case_anchors)
    if max(canonical_similarity, centroid_similarity) < settings.issue_detection_member_borderline_threshold:
        return False
    return any(
        required.issubset(anchors)
        for required in (
            {"entity", "location", "event_context"},
            {"entity", "location", "event_type"},
            {"entity", "event_date", "event_context"},
            {"location", "event_date", "event_context"},
            {"location", "event_date", "event_type"},
        )
    )


def _issue_merge_blocking_conflicts(
    *,
    left: dict[str, Any],
    right: dict[str, Any],
    shared_case_anchors: list[str] | set[str],
    conflict_reasons: list[str] | set[str],
    canonical_similarity: float,
    centroid_similarity: float,
    parent_event_compatible: bool,
) -> list[str]:
    conflicts = set(
        _compatibility_conflicts(
            conflict_reasons,
            parent_event_compatible=parent_event_compatible,
        )
    )
    if (
        "identifying_detail_mismatch" in conflicts
        and _issue_merge_allows_case_update_conflicts(left, right)
        and _has_strong_same_case_evidence(
            shared_case_anchors,
            canonical_similarity=canonical_similarity,
            centroid_similarity=centroid_similarity,
        )
    ):
        conflicts.remove("identifying_detail_mismatch")
    return list(conflicts)


def _specific_event_merge_guard_reason(left: dict[str, Any], right: dict[str, Any]) -> str | None:
    if _issue_scope_pair(left, right) != {_SPECIFIC_EVENT_SCOPE}:
        return None
    if _specific_event_temporal_relation(left, right) == "SEPARATED":
        return "specific_event_temporal_mismatch"
    left_action_tokens = _primary_event_action_tokens(left)
    right_action_tokens = _primary_event_action_tokens(right)
    if not left_action_tokens or not right_action_tokens:
        return None
    overlap_count, overlap_ratio = _event_token_overlap(left_action_tokens, right_action_tokens)
    if overlap_count == 0 or overlap_ratio < 0.34:
        return "specific_event_primary_action_mismatch"
    return None


def _specific_event_temporal_relation(left: dict[str, Any], right: dict[str, Any]) -> str:
    if _issue_scope_pair(left, right) != {_SPECIFIC_EVENT_SCOPE}:
        return "NOT_APPLICABLE"
    left_range = _issue_temporal_range(left)
    right_range = _issue_temporal_range(right)
    if left_range is None or right_range is None:
        return "UNKNOWN"
    left_start, left_end = left_range
    right_start, right_end = right_range
    if left_start <= right_end and right_start <= left_end:
        return "STRONG"
    distance_days = min(abs((left_start - right_end).days), abs((right_start - left_end).days))
    if distance_days <= 1:
        return "NEAR"
    return "SEPARATED"


def _issue_temporal_range(issue: dict[str, Any]) -> tuple[date, date] | None:
    event_date_value = _normalize_event_date(issue.get("event_date"))
    start_value = _normalize_event_date(issue.get("event_start_date")) or event_date_value
    end_value = _normalize_event_date(issue.get("event_end_date")) or event_date_value
    if not start_value or not end_value:
        return None
    try:
        start_date = datetime.fromisoformat(start_value).date()
        end_date = datetime.fromisoformat(end_value).date()
    except ValueError:
        return None
    if end_date < start_date:
        start_date, end_date = end_date, start_date
    return start_date, end_date


def _primary_event_action_text(issue: dict[str, Any]) -> str:
    event_type = _normalize_fact_text(issue.get("event_type"))
    if event_type:
        return event_type[:180]
    tokens = _event_context_tokens(issue.get("issue_name"), issue.get("canonical_event_summary"), limit=8)
    return " ".join(tokens)[:180]


def _primary_event_action_tokens(issue: dict[str, Any]) -> set[str]:
    event_type_tokens = _event_type_token_set(issue.get("event_type"))
    if event_type_tokens:
        return event_type_tokens
    return set(_event_context_tokens(issue.get("issue_name"), issue.get("canonical_event_summary"), limit=8))


def _has_auto_action_conflict(conflict_reasons: list[str] | set[str]) -> bool:
    return bool(set(conflict_reasons) & _AUTO_ACTION_CONFLICTS)


def _has_hard_case_conflict(conflict_reasons: list[str] | set[str]) -> bool:
    conflicts = set(conflict_reasons)
    return any(combination.issubset(conflicts) for combination in _HARD_CASE_CONFLICT_COMBINATIONS)


def _case_anchor_compatible(
    shared_case_anchors: list[str] | set[str],
    conflict_reasons: list[str] | set[str],
    *,
    allow_context_only: bool = False,
    parent_event_compatible: bool = False,
) -> bool:
    conflicts = set(conflict_reasons)
    if _has_hard_case_conflict(conflicts) and not parent_event_compatible:
        return False
    effective_conflicts = _compatibility_conflicts(
        conflicts,
        parent_event_compatible=parent_event_compatible,
    )
    anchors = set(_sanitize_shared_case_anchors(shared_case_anchors, effective_conflicts))
    if parent_event_compatible:
        return True
    structured_anchors = anchors & _STRUCTURED_CASE_ANCHORS
    context_anchors = anchors & _CONTEXT_CASE_ANCHORS
    if len(structured_anchors) >= 2:
        return True
    if structured_anchors and context_anchors:
        return True
    if (
        allow_context_only
        and "event_context" in anchors
        and "event_tokens_mismatch" not in conflicts
        and "location_mismatch" not in conflicts
        and "event_date_far" not in conflicts
    ):
        return True
    return False


def _subtopic_compatible(left: Any, right: Any) -> bool:
    if left in {None, ""} or right in {None, ""}:
        return True
    return str(left) == str(right)


def _should_compare_despite_subtopic_mismatch(
    *,
    left_subtopic: Any,
    right_subtopic: Any,
    left_facts: dict[str, Any],
    right_facts: dict[str, Any],
    left_scope: Any,
    right_scope: Any,
) -> bool:
    if _subtopic_compatible(left_subtopic, right_subtopic):
        return True
    consistency = _check_event_consistency(left_facts, right_facts)
    raw_anchors = _shared_case_anchors(left_facts, right_facts)
    parent_event_compatible = _same_parent_event_compatible(
        left_facts,
        right_facts,
        raw_anchors,
        consistency["reasons"],
    )
    anchors = set(
        _sanitize_shared_case_anchors(
            raw_anchors,
            _compatibility_conflicts(
                consistency["reasons"],
                parent_event_compatible=parent_event_compatible,
            ),
        )
    )
    has_case_anchor = _case_anchor_compatible(
        anchors,
        list(consistency["reasons"]),
        allow_context_only=True,
        parent_event_compatible=parent_event_compatible,
    )
    is_ongoing_case = "ONGOING_CASE" in {str(left_scope or ""), str(right_scope or "")}
    return has_case_anchor and is_ongoing_case


def _should_retry_issue_metadata_attempt(exc: Exception, *, attempt_mode: str) -> bool:
    error_kind = _issue_metadata_error_kind(exc)
    if error_kind in {"non_retryable", "provider_request_failed", "reasoning_budget_exhausted"}:
        return False
    if error_kind in {"provider_timeout", "provider_transient_error"}:
        return False
    if attempt_mode == "generate":
        return error_kind in {"provider_empty_response", "truncated_json", "invalid_json", "schema_invalid"}
    if attempt_mode == "generate_retry":
        return error_kind in {"truncated_json", "invalid_json", "schema_invalid"}
    if attempt_mode == "repair":
        return error_kind in {"provider_empty_response", "truncated_json", "invalid_json", "schema_invalid"}
    return False


def _should_use_issue_detection_budget_recovery(
    error_kind: str,
    *,
    attempt_mode: str,
    recovery_used: bool,
) -> bool:
    return (
        error_kind == "reasoning_budget_exhausted"
        and attempt_mode != "budget_recovery"
        and not recovery_used
    )


def _issue_detection_terminal_error_kind(error_kind: str, *, attempt_mode: str) -> str:
    if error_kind == "reasoning_budget_exhausted" and attempt_mode == "budget_recovery":
        return "reasoning_budget_exhausted_after_recovery"
    return error_kind


def _merge_llm_error_kind(exc: Exception) -> str:
    client_error_kind = _llm_client_error_kind(exc)
    if client_error_kind is not None:
        return client_error_kind
    if isinstance(exc, (json.JSONDecodeError, TypeError)):
        return "invalid_json"
    return "non_retryable"


def _issue_metadata_error_kind(exc: Exception) -> str:
    finish_reason = getattr(exc, "finish_reason", None)
    client_error_kind = _llm_client_error_kind(exc)
    if client_error_kind is not None:
        return client_error_kind
    if isinstance(exc, IssueDetectionError):
        message = str(exc)
        if finish_reason == "length" or "terpotong" in message:
            return "truncated_json"
        if "bukan JSON valid" in message or "harus JSON object" in message:
            return "invalid_json"
        if "tidak lengkap" in message:
            return "schema_invalid"
    return "non_retryable"


def _llm_client_error_kind(exc: Exception) -> str | None:
    if not isinstance(exc, LlmClientError):
        return None
    finish_reason = getattr(exc, "finish_reason", None)
    content_is_empty = bool(getattr(exc, "content_is_empty", False))
    reasoning_only = bool(getattr(exc, "reasoning_only", False))
    if isinstance(exc, LlmTimeoutError):
        return "provider_timeout"
    if finish_reason == "length" and content_is_empty and reasoning_only:
        return "reasoning_budget_exhausted"
    if content_is_empty:
        return "provider_empty_response"
    if finish_reason == "length":
        return "provider_length_response"
    if _is_transient_llm_client_error(exc):
        return "provider_transient_error"
    return "provider_request_failed"


def _is_transient_llm_client_error(exc: LlmClientError) -> bool:
    message = str(exc).lower()
    transient_markers = (
        "timeout",
        "timed out",
        "connection reset",
        "connection aborted",
        "temporarily unavailable",
        "rate limit",
        "429",
        "500",
        "502",
        "503",
        "504",
        "server error",
    )
    return any(marker in message for marker in transient_markers)


def _llm_error_token_counts(exc: Exception) -> dict[str, int | None]:
    token_counts = getattr(exc, "token_counts", None)
    if not isinstance(token_counts, dict):
        return {"input_token_count": None, "output_token_count": None}
    return {
        "input_token_count": token_counts.get("input_token_count"),
        "output_token_count": token_counts.get("output_token_count"),
    }


def _compact_repair_raw_content(text: str | None, *, limit: int = 240) -> str:
    if not text:
        return ""
    raw = text.strip()
    if len(raw) <= limit:
        return raw
    head = raw[: min(140, limit // 2)].rstrip()
    tail = raw[-min(80, max(40, limit // 3)) :].lstrip()
    return f"{head} ... {tail}"


def _normalize_issue_metadata_json(text: str | None) -> str:
    if text is None:
        return ""
    stripped = text.strip()
    if not stripped:
        return ""

    lines = stripped.splitlines()
    if lines and lines[0].strip().lower() in {"```", "```json"}:
        lines = lines[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        stripped = "\n".join(lines).strip()

    if stripped.lower().startswith("json"):
        remainder = stripped[4:].lstrip()
        if remainder.startswith(("{", "[")):
            stripped = remainder
    return stripped


def _raw_output_snippet(text: str | None, *, limit: int = 500) -> str:
    raw = "" if text is None else text
    if len(raw) > limit:
        raw = f"{raw[:limit]}...[truncated {len(raw) - limit} chars]"
    return repr(raw)


def _cluster_label_distribution(labels: Any) -> dict[int, int]:
    counts: dict[int, int] = {}
    for raw_label in labels:
        label = int(raw_label)
        counts[label] = counts.get(label, 0) + 1
    return counts


def _extract_token_counts(raw_response: Any) -> dict[str, int | None]:
    usage = getattr(raw_response, "usage", None)
    if usage is None:
        return {"input_token_count": None, "output_token_count": None}
    return {
        "input_token_count": getattr(usage, "prompt_tokens", None)
        or getattr(usage, "input_tokens", None),
        "output_token_count": getattr(usage, "completion_tokens", None)
        or getattr(usage, "output_tokens", None),
    }


def _extract_finish_reason(raw_response: Any) -> str | None:
    choices = getattr(raw_response, "choices", None)
    if not choices and isinstance(raw_response, dict):
        choices = raw_response.get("choices")
    if not choices:
        return None
    first_choice = choices[0]
    value = getattr(first_choice, "finish_reason", None)
    if value is None and isinstance(first_choice, dict):
        value = first_choice.get("finish_reason")
    return value


def _extract_reasoning_tokens(raw_response: Any) -> int | None:
    usage = getattr(raw_response, "usage", None)
    if usage is None and isinstance(raw_response, dict):
        usage = raw_response.get("usage")
    if usage is None:
        return None
    if isinstance(usage, dict):
        completion_details = usage.get("completion_tokens_details") or {}
        if isinstance(completion_details, dict) and completion_details.get("reasoning_tokens") is not None:
            return int(completion_details["reasoning_tokens"])
        if usage.get("reasoning_tokens") is not None:
            return int(usage["reasoning_tokens"])
        return None
    completion_details = getattr(usage, "completion_tokens_details", None)
    if completion_details is not None:
        reasoning_tokens = getattr(completion_details, "reasoning_tokens", None)
        if reasoning_tokens is not None:
            return int(reasoning_tokens)
    reasoning_tokens = getattr(usage, "reasoning_tokens", None)
    return int(reasoning_tokens) if reasoning_tokens is not None else None


def _truncate_raw_content(text: str | None, *, limit: int = 500) -> str:
    raw = "" if text is None else text
    if len(raw) <= limit:
        return raw
    return f"{raw[:limit]}...[truncated {len(raw) - limit} chars]"


def _representative_members(members: list[dict[str, Any]], centroid: list[float]) -> list[dict[str, Any]]:
    if not members:
        return []
    informative = [
        item for item in members if _caption_information_score(str(item.get("caption_clean") or "")) > 0
    ] or list(members)
    ranked = sorted(
        informative,
        key=lambda item: (
            _cosine(item["embedding"], centroid),
            _caption_information_score(str(item.get("caption_clean") or "")),
        ),
        reverse=True,
    )
    medoid = ranked[0]
    selected = [medoid]
    while len(selected) < min(3, len(ranked)):
        best_item = None
        best_score = None
        for item in ranked:
            if item in selected:
                continue
            if any(
                _cosine(item["embedding"], other["embedding"]) >= settings.issue_detection_duplicate_similarity_threshold
                for other in selected
            ):
                continue
            diversity = min(1 - _cosine(item["embedding"], other["embedding"]) for other in selected)
            author_bonus = 0.05 if _author_is_new(item, selected) else 0.0
            score = diversity + author_bonus + (_caption_information_score(str(item.get("caption_clean") or "")) / 1000)
            if best_score is None or score > best_score:
                best_item = item
                best_score = score
        if best_item is None:
            break
        selected.append(best_item)
    return selected or ranked[:3]


def _author_is_new(item: dict[str, Any], selected: list[dict[str, Any]]) -> bool:
    author = str(item.get("author_username") or "").strip().lower()
    if not author:
        return False
    existing = {str(other.get("author_username") or "").strip().lower() for other in selected}
    return author not in existing


def _cluster_quality_metrics(vectors: list[list[float]]) -> dict[str, float]:
    similarities: list[float] = []
    for index, left in enumerate(vectors):
        for right in vectors[index + 1 :]:
            similarities.append(_cosine(left, right))
    if not similarities:
        return {
            "mean_pairwise_similarity": 1.0,
            "min_pairwise_similarity": 1.0,
            "p10_pairwise_similarity": 1.0,
            "cluster_diameter": 0.0,
        }
    ordered = sorted(similarities)
    p10_index = max(0, math.ceil(0.1 * len(ordered)) - 1)
    min_similarity = ordered[0]
    return {
        "mean_pairwise_similarity": sum(ordered) / len(ordered),
        "min_pairwise_similarity": min_similarity,
        "p10_pairwise_similarity": ordered[p10_index],
        "cluster_diameter": 1.0 - min_similarity,
    }


def _build_event_embedding_text(caption: str) -> str:
    cleaned = " ".join(caption.split())
    for pattern in _BOILERPLATE_PATTERNS:
        cleaned = re.sub(pattern, "", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"(?:#|@)\S+", " ", cleaned)
    cleaned = re.sub(r"\s{2,}", " ", cleaned).strip()
    return cleaned or "konten sosial"


def _build_embedding_input(text: str) -> str:
    return f"passage: {text.strip()}"


def _normalize_event_date(value: Any) -> str | None:
    if value in {None, ""}:
        return None
    if isinstance(value, datetime):
        return value.date().isoformat()
    raw = str(value).strip()
    if not raw:
        return None
    try:
        return datetime.fromisoformat(raw).date().isoformat()
    except ValueError:
        return raw if re.fullmatch(r"\d{4}-\d{2}-\d{2}", raw) else None


def _extract_event_facts(
    *,
    caption: str,
    published_at: datetime | None = None,
    main_event: Any | None = None,
    main_entity: Any | None = None,
    location: Any | None = None,
    event_date: Any | None = None,
) -> dict[str, Any]:
    text = " ".join(
        part
        for part in [
            str(main_event or "").strip(),
            caption.strip(),
        ]
        if part
    )
    text = " ".join(text.split())
    normalized = text.casefold()
    return {
        "normalized_text": normalized,
        "location": _normalize_fact_text(location),
        "event_date": _normalize_event_date(event_date),
        "main_entity": _normalize_fact_text(main_entity),
        "event_tokens": _event_context_tokens(text),
        "event_type": "",
        "identifying_details": _extract_identifying_details(text),
    }


def _issue_facts(issue: dict[str, Any]) -> dict[str, Any]:
    summary = " ".join(
        str(part or "").strip()
        for part in [
            issue.get("issue_name"),
            issue.get("canonical_event_summary"),
        ]
        if str(part or "").strip()
    )
    location = _normalize_fact_text(issue.get("location"))
    primary_location = _normalize_fact_text(issue.get("primary_location")) or location
    main_entity = _normalize_fact_text(issue.get("main_entity"))
    event_date = _normalize_event_date(issue.get("event_date"))
    event_type = _normalize_fact_text(issue.get("event_type"))
    related_entities = [
        _normalize_fact_text(item)
        for item in (issue.get("related_entities") or [])
        if _normalize_fact_text(item)
    ]
    locations = [
        _normalize_fact_text(item)
        for item in (issue.get("locations") or [])
        if _normalize_fact_text(item)
    ]
    return {
        "normalized_text": summary.casefold(),
        "location": primary_location,
        "locations": locations,
        "event_date": event_date,
        "event_start_date": _normalize_event_date(issue.get("event_start_date")) or event_date,
        "event_end_date": _normalize_event_date(issue.get("event_end_date")) or event_date,
        "main_entity": main_entity,
        "related_entities": related_entities,
        "event_type": event_type,
        "event_tokens": _event_context_tokens(summary, event_type, main_entity, location),
        "identifying_details": _extract_identifying_details(
            summary,
            event_type,
            main_entity,
            location,
        ),
    }


def _check_event_consistency(content_facts: dict[str, Any], issue_facts: dict[str, Any]) -> dict[str, Any]:
    reasons: list[str] = []
    structured_conflicts = 0
    context_conflict = False
    matched = 0
    compared = 0
    structured_fields = (
        ("location", "locations", "location_mismatch"),
        ("main_entity", "related_entities", "main_entity_mismatch"),
    )
    for primary_key, collection_key, mismatch_reason in structured_fields:
        left_values = _fact_values(content_facts, primary_key, collection_key)
        right_values = _fact_values(issue_facts, primary_key, collection_key)
        if not left_values or not right_values:
            continue
        compared += 1
        if _facts_overlap(left_values, right_values):
            matched += 1
        else:
            structured_conflicts += 1
            reasons.append(mismatch_reason)
    left_details = set(content_facts.get("identifying_details") or [])
    right_details = set(issue_facts.get("identifying_details") or [])
    if left_details and right_details:
        compared += 1
        if left_details & right_details:
            matched += 1
        else:
            structured_conflicts += 1
            reasons.append("identifying_detail_mismatch")
    date_relation = _event_date_relation(content_facts.get("event_date"), issue_facts.get("event_date"))
    if date_relation != "UNKNOWN":
        compared += 1
        if date_relation == "CONSISTENT":
            matched += 1
        elif date_relation == "FAR":
            reasons.append("event_date_far")
    left_tokens = set(content_facts.get("event_tokens") or [])
    right_tokens = set(issue_facts.get("event_tokens") or [])
    if left_tokens and right_tokens:
        overlap_count, overlap = _event_token_overlap(left_tokens, right_tokens)
        compared += 1
        if overlap >= 0.5:
            matched += 1
        elif overlap < 0.2 and overlap_count < 2:
            context_conflict = True
            reasons.append("event_tokens_mismatch")
    event_type_tokens = set(_fact_tokens(issue_facts.get("event_type")))
    if event_type_tokens and left_tokens:
        compared += 1
        if event_type_tokens & left_tokens:
            matched += 1
    continuation_context = _has_continuation_context(
        str(content_facts.get("normalized_text") or ""),
        str(issue_facts.get("normalized_text") or ""),
    )
    if compared == 0:
        status = "UNKNOWN"
    elif structured_conflicts >= 2 and not continuation_context:
        status = "INCONSISTENT"
    elif (
        structured_conflicts >= 1
        and context_conflict
        and "event_date_far" in reasons
        and not continuation_context
    ):
        status = "INCONSISTENT"
    elif structured_conflicts == 0:
        status = "CONSISTENT" if matched > 0 else "UNKNOWN"
    elif reasons:
        status = "PARTIAL"
    else:
        status = "CONSISTENT"
    return {"status": status, "reasons": reasons}


def _normalize_fact_text(value: Any) -> str:
    raw = str(value or "").strip().casefold()
    if raw in {"", "none", "null", "-"}:
        return ""
    return " ".join(raw.split())


def _event_context_tokens(*values: Any, limit: int = 12) -> list[str]:
    ignored_tokens = {
        "atau",
        "dalam",
        "dan",
        "dari",
        "dengan",
        "ini",
        "itu",
        "karena",
        "oleh",
        "pada",
        "saat",
        "setelah",
        "the",
        "untuk",
        "yang",
    }
    tokens: list[str] = []
    for value in values:
        for token in _fact_tokens(value):
            if token in ignored_tokens or len(token) < 3:
                continue
            if token not in tokens:
                tokens.append(token)
            if len(tokens) >= limit:
                return tokens
    return tokens


def _extract_identifying_details(*values: Any) -> list[str]:
    raw_text = " ".join(str(value or "") for value in values if str(value or "").strip())
    if not raw_text:
        return []
    details: set[str] = set()
    for match in re.finditer(r"\bm\s*([0-9]+(?:[,.][0-9]+)?)\b", raw_text, flags=re.IGNORECASE):
        details.add(f"m{match.group(1).replace(',', '.')}")
    for match in re.finditer(
        r"\b(?:magnitudo|magnitude)\s*([0-9]+(?:[,.][0-9]+)?)\b",
        raw_text,
        flags=re.IGNORECASE,
    ):
        details.add(f"m{match.group(1).replace(',', '.')}")
    common_acronyms = {
        "bmkg",
        "bnpb",
        "dki",
        "diy",
        "kpk",
        "ntb",
        "ntt",
        "polri",
        "ri",
        "tni",
    }
    for acronym in re.findall(r"\b[A-Z][A-Z0-9]{1,}(?:-[A-Z0-9]+)?\b", raw_text):
        normalized = acronym.casefold()
        if normalized in common_acronyms or re.fullmatch(r"m\d+", normalized):
            continue
        details.add(normalized)
    return sorted(details)


def _fact_tokens(value: Any) -> list[str]:
    text = _normalize_fact_text(value)
    return [
        token
        for token in re.findall(r"[a-z0-9]+", text)
        if token not in {"dan", "atau", "the", "di", "ke", "dari", "kab", "kota", "provinsi"}
    ]


def _facts_similar(left: str, right: str) -> bool:
    left_tokens = set(_fact_tokens(left))
    right_tokens = set(_fact_tokens(right))
    if not left_tokens or not right_tokens:
        return False
    if left_tokens & right_tokens:
        return True
    left_compact = "".join(left_tokens)
    right_compact = "".join(right_tokens)
    return left_compact in right_compact or right_compact in left_compact


def _event_date_relation(left: Any, right: Any) -> str:
    left_date = _normalize_event_date(left)
    right_date = _normalize_event_date(right)
    if not left_date or not right_date:
        return "UNKNOWN"
    try:
        left_dt = datetime.fromisoformat(left_date).date()
        right_dt = datetime.fromisoformat(right_date).date()
    except ValueError:
        return "UNKNOWN"
    delta_days = abs((left_dt - right_dt).days)
    if delta_days <= 14:
        return "CONSISTENT"
    if delta_days > 45:
        return "FAR"
    return "LOOSE"


def _event_date_range_relation(value: Any, start: Any, end: Any) -> str:
    event_date = _normalize_event_date(value)
    start_date = _normalize_event_date(start)
    end_date = _normalize_event_date(end)
    if not event_date or not start_date or not end_date:
        return "UNKNOWN"
    try:
        current = datetime.fromisoformat(event_date).date()
        start_dt = datetime.fromisoformat(start_date).date()
        end_dt = datetime.fromisoformat(end_date).date()
    except ValueError:
        return "UNKNOWN"
    if start_dt <= current <= end_dt:
        return "CONSISTENT"
    distance = min(abs((current - start_dt).days), abs((current - end_dt).days))
    if distance <= 30:
        return "LOOSE"
    if distance > 90:
        return "FAR"
    return "UNKNOWN"


def _has_continuation_context(*texts: str) -> bool:
    continuation_terms = {
        "lanjutan",
        "update",
        "perkembangan",
        "evakuasi",
        "penyelidikan",
        "investigasi",
        "korban",
        "terbaru",
        "susulan",
        "penanganan",
    }
    tokens: set[str] = set()
    for text in texts:
        tokens.update(_fact_tokens(text))
    return bool(tokens & continuation_terms)


def _cohesion(vectors: list[list[float]]) -> float:
    if len(vectors) < 2:
        return 1.0
    total = 0.0
    pairs = 0
    for index, left in enumerate(vectors):
        for right in vectors[index + 1 :]:
            total += _cosine(left, right)
            pairs += 1
    return total / pairs if pairs else 0.0


def _duplicate_dominance(vectors: list[list[float]]) -> float:
    if not vectors:
        return 0.0
    visited: set[int] = set()
    largest = 1
    for index, vector in enumerate(vectors):
        if index in visited:
            continue
        group = {index}
        for other_index, other in enumerate(vectors):
            if other_index == index:
                continue
            if _cosine(vector, other) >= settings.issue_detection_duplicate_similarity_threshold:
                group.add(other_index)
        visited.update(group)
        largest = max(largest, len(group))
    return largest / len(vectors)


def _centroid(vectors: list[list[float]]) -> list[float]:
    if not vectors:
        return []
    dimensions = len(vectors[0])
    averaged = [sum(vector[index] for vector in vectors) / len(vectors) for index in range(dimensions)]
    return _normalize(averaged)


def _normalize(vector: list[float]) -> list[float]:
    norm = math.sqrt(sum(value * value for value in vector))
    if norm == 0:
        return vector
    return [float(value / norm) for value in vector]


def _cosine(left: list[float], right: list[float]) -> float:
    if not left or not right or len(left) != len(right):
        return 0.0
    return float(sum(a * b for a, b in zip(left, right, strict=True)))


def _estimate_tokens(text: str) -> int:
    return max(1, (len(text) + 2) // 3)


def _caption_information_score(text: str) -> int:
    stripped = " ".join(text.split())
    if len(stripped) < 24:
        return 0
    unique_words = {word.lower() for word in stripped.split() if len(word) > 2}
    return len(unique_words)


def _limit_text_tokens(text: str, max_tokens: int) -> str:
    if _estimate_tokens(text) <= max_tokens:
        return text
    max_chars = max(1, max_tokens * 3)
    truncated = text[:max_chars].rstrip()
    newline_boundary = truncated.rfind("\n")
    if newline_boundary > max_chars // 2:
        return truncated[:newline_boundary].rstrip()
    word_boundary = truncated.rfind(" ")
    if word_boundary > max_chars // 2:
        return truncated[:word_boundary].rstrip()
    return truncated


def _dominant_subtopic(members: list[dict[str, Any]]) -> str | None:
    counts = _subtopic_distribution(members)
    if not counts:
        return None
    return max(counts.items(), key=lambda item: item[1])[0]


def _subtopic_distribution(members: list[dict[str, Any]]) -> dict[str, int]:
    counts: dict[str, int] = {}
    for member in members:
        subtopic = str(member.get("subtopic") or "UNKNOWN")
        counts[subtopic] = counts.get(subtopic, 0) + 1
    return dict(sorted(counts.items(), key=lambda item: (-item[1], item[0])))


def _subtopic_consistency_ratio(members: list[dict[str, Any]]) -> float:
    distribution = _subtopic_distribution(members)
    if not members or not distribution:
        return 0.0
    return max(distribution.values()) / len(members)


def _assignment_status_distribution(members: list[dict[str, Any]]) -> dict[str, int]:
    counts: dict[str, int] = {}
    for member in members:
        status = str(member.get("assignment_status") or "PENDING")
        counts[status] = counts.get(status, 0) + 1
    return dict(sorted(counts.items()))


def _ids_hash(members: list[dict[str, Any]]) -> str:
    value = sum(int(member["id"]) for member in members)
    return f"{value:x}"


def _cluster_member_fingerprint(members: list[dict[str, Any]]) -> str:
    raw = ",".join(str(int(member["id"])) for member in sorted(members, key=lambda item: int(item["id"])))
    return sha1(raw.encode("utf-8")).hexdigest()


def _safe_index_name(value: str) -> str:
    return "".join(char if char.isalnum() or char in ("-", "_") else "_" for char in value)[:80]


def _log_candidate_diagnostics(platform: str) -> None:
    try:
        diagnostics = get_issue_detection_candidate_diagnostics(
            platform=platform,
            embedding_model=settings.issue_detection_embedding_model,
            embedding_version=settings.issue_detection_embedding_version,
            assignment_version=settings.issue_detection_assignment_version,
            assignment_window_days=settings.issue_detection_candidate_window_days,
            cluster_window_days=settings.issue_detection_cluster_window_days,
        )
    except Exception:
        logger.exception("Issue detection candidate diagnostics failed: platform=%s", platform)
        return
    logger.warning(
        "Issue detection candidate diagnostics: platform=%s counts=%s",
        platform,
        diagnostics,
    )
