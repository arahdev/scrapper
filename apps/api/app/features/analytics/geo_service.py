from __future__ import annotations

from datetime import UTC, date, datetime, time, timedelta
from typing import Any

from fastapi import HTTPException, status

from app.config import settings
from app.features.analytics import repository
from app.features.analytics.schemas import GeoAnalyticsFilters, GeoGrowthMetric

DEFAULT_RANGE_DAYS = 7
MAX_REGION_GROWTH_LIMIT = 100
FAST_GROWTH_MIN_CURRENT = 5
FAST_GROWTH_PERCENT = 100.0


def build_filters(
    *,
    start_date: date | None = None,
    end_date: date | None = None,
    platform: str | None = None,
    primary_topic: str | None = None,
    subtopic: str | None = None,
    issue_id: int | None = None,
) -> GeoAnalyticsFilters:
    if start_date is not None and end_date is not None and start_date > end_date:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="start_date tidak boleh lebih besar dari end_date.",
        )
    return GeoAnalyticsFilters(
        start_date=start_date,
        end_date=end_date,
        platform=_clean_string(platform),
        primary_topic=_clean_string(primary_topic),
        subtopic=_clean_string(subtopic),
        issue_id=issue_id,
    )


def get_region_growth_map(
    *,
    filters: GeoAnalyticsFilters,
    level: str,
    region_codes: list[str],
) -> dict[str, GeoGrowthMetric]:
    if not region_codes:
        return {}
    period = _resolve_period(filters)
    rows = repository.list_geo_region_growth_counts(
        filters=filters,
        level=level,
        current_start=period["current_start"],
        current_end=period["current_end"],
        previous_start=period["previous_start"],
        previous_end=period["previous_end"],
        region_codes=list(dict.fromkeys(region_codes)),
    )
    return {str(row["region_code"]): _growth_metric(row=row, period=period) for row in rows}


def list_region_growth(
    *,
    filters: GeoAnalyticsFilters,
    level: str,
    limit: int,
) -> list[GeoGrowthMetric]:
    period = _resolve_period(filters)
    rows = repository.list_geo_region_growth_counts(
        filters=filters,
        level=level,
        current_start=period["current_start"],
        current_end=period["current_end"],
        previous_start=period["previous_start"],
        previous_end=period["previous_end"],
        limit=min(max(int(limit), 1), MAX_REGION_GROWTH_LIMIT),
    )
    return [_growth_metric(row=row, period=period) for row in rows]


def get_fastest_growing_region(
    *,
    filters: GeoAnalyticsFilters,
    level: str,
) -> GeoGrowthMetric | None:
    items = list_region_growth(filters=filters, level=level, limit=MAX_REGION_GROWTH_LIMIT)
    return next((item for item in items if item.available and (item.absolute_growth or 0) > 0), None)


def get_top_issue_by_region(
    *,
    filters: GeoAnalyticsFilters,
    level: str,
    region_codes: list[str],
    assignment_version: str | None = None,
) -> dict[str, dict[str, Any]]:
    return repository.get_geo_top_issue_by_region(
        filters=filters,
        level=level,
        region_codes=list(dict.fromkeys(region_codes)),
        assignment_version=assignment_version or settings.issue_detection_assignment_version,
    )


def list_region_issues(
    *,
    filters: GeoAnalyticsFilters,
    level: str,
    region_code: str,
    page: int,
    page_size: int,
    assignment_version: str | None = None,
) -> dict[str, Any]:
    clean_region_code = region_code.strip()
    if not clean_region_code:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="region_code wajib diisi.",
        )
    safe_page = max(int(page), 1)
    safe_page_size = min(max(int(page_size), 1), 100)
    return repository.list_geo_region_issues(
        filters=filters,
        level=level,
        region_code=clean_region_code,
        assignment_version=assignment_version or settings.issue_detection_assignment_version,
        page=safe_page,
        page_size=safe_page_size,
    )


def get_region_activity_trend(
    *,
    filters: GeoAnalyticsFilters,
    level: str,
    region_code: str,
) -> list[dict[str, Any]]:
    date_from, date_to = _resolved_dates(filters)
    return repository.get_geo_activity_trend(
        filters=filters,
        level=level,
        region_code=region_code,
        date_from=date_from,
        date_to=date_to,
    )


def empty_growth_metric(
    *,
    region_code: str,
    region_name: str | None = None,
    parent_code: str | None = None,
    filters: GeoAnalyticsFilters | None = None,
) -> GeoGrowthMetric:
    period = _resolve_period(filters or GeoAnalyticsFilters())
    return GeoGrowthMetric(
        available=False,
        status="unavailable",
        reason="Growth data unavailable",
        region_code=region_code,
        region_name=region_name,
        parent_code=parent_code,
        current_period_start=period["current_start"],
        current_period_end=period["current_end"],
        previous_period_start=period["previous_start"],
        previous_period_end=period["previous_end"],
    )


def _resolve_period(filters: GeoAnalyticsFilters) -> dict[str, datetime]:
    date_from, date_to = _resolved_dates(filters)
    current_start = datetime.combine(date_from, time.min, tzinfo=UTC)
    current_end = datetime.combine(date_to + timedelta(days=1), time.min, tzinfo=UTC)
    period_days = max(1, (date_to - date_from).days + 1)
    previous_end = current_start
    previous_start = previous_end - timedelta(days=period_days)
    return {
        "current_start": current_start,
        "current_end": current_end,
        "previous_start": previous_start,
        "previous_end": previous_end,
    }


def _resolved_dates(filters: GeoAnalyticsFilters) -> tuple[date, date]:
    today = datetime.now(UTC).date()
    resolved_to = filters.end_date or today
    resolved_from = filters.start_date or (resolved_to - timedelta(days=DEFAULT_RANGE_DAYS - 1))
    return resolved_from, resolved_to


def _growth_metric(*, row: dict[str, Any], period: dict[str, datetime]) -> GeoGrowthMetric:
    current_value = int(row.get("current_value") or 0)
    previous_value = int(row.get("previous_value") or 0)
    absolute_growth = current_value - previous_value
    growth_percent = _growth_percent(current_value, previous_value)
    available = previous_value > 0
    return GeoGrowthMetric(
        available=available,
        status="available" if available else "unavailable",
        reason=None if available else "Growth data unavailable",
        region_code=str(row["region_code"]),
        region_name=row.get("region_name"),
        parent_code=row.get("parent_code"),
        current_value=current_value,
        previous_value=previous_value,
        absolute_growth=absolute_growth,
        growth_percent=growth_percent,
        velocity=float(current_value),
        warning_signal=_fast_growth_signal(
            current_value=current_value,
            previous_value=previous_value,
            growth_percent=growth_percent,
        ),
        current_period_start=period["current_start"],
        current_period_end=period["current_end"],
        previous_period_start=period["previous_start"],
        previous_period_end=period["previous_end"],
    )


def _growth_percent(current_value: int, previous_value: int) -> float | None:
    if previous_value == 0:
        return None
    return round(((current_value - previous_value) / previous_value) * 100, 1)


def _fast_growth_signal(*, current_value: int, previous_value: int, growth_percent: float | None) -> str | None:
    if current_value < FAST_GROWTH_MIN_CURRENT:
        return None
    if previous_value <= 0 or growth_percent is None:
        return None
    if growth_percent >= FAST_GROWTH_PERCENT:
        return "FAST_GROWING_REGION"
    return None


def _clean_string(value: str | None) -> str | None:
    cleaned = (value or "").strip()
    if not cleaned or cleaned.lower() in {"all", "semua"}:
        return None
    return cleaned
