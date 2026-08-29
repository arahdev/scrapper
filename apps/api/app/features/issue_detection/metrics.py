# ruff: noqa: F403,F405
"""Read issue summaries and refresh precomputed growth and priority metrics."""

from __future__ import annotations

from ._runtime import *

from .domain import IssueCluster, IssueDetectionError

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


__all__ = [name for name in globals() if not name.startswith("__")]
