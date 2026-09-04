from __future__ import annotations

from typing import Any

from app.config import settings
from app.features.analytics import repository
from app.features.analytics.schemas import (
    AnalyticsFilters,
    EngagementContentItem,
    HighEngagementContents,
    TimeSeriesGranularity,
    TopContentResponse,
    TopContentSort,
)

MAX_HIGH_ENGAGEMENT_LIMIT = 50


def get_time_series(
    filters: AnalyticsFilters,
    *,
    granularity: TimeSeriesGranularity = "day",
) -> dict[str, Any]:
    return repository.get_engagement(filters, granularity=granularity)


def get_high_engagement_contents(
    *,
    platform: str,
    limit: int,
    assignment_version: str | None = None,
) -> HighEngagementContents:
    safe_limit = min(max(int(limit), 1), MAX_HIGH_ENGAGEMENT_LIMIT)
    rows = repository.list_high_engagement_contents(
        platform=platform,
        assignment_version=assignment_version or settings.issue_detection_assignment_version,
        limit=safe_limit,
    )
    return HighEngagementContents(
        available=True,
        status="available",
        items=[EngagementContentItem(**row) for row in rows],
    )


def get_top_contents(
    *,
    filters: AnalyticsFilters,
    limit: int,
    sort: TopContentSort,
    assignment_version: str | None = None,
) -> TopContentResponse:
    safe_limit = min(max(int(limit), 1), MAX_HIGH_ENGAGEMENT_LIMIT)
    rows = repository.list_top_contents(
        filters=filters,
        assignment_version=assignment_version or settings.issue_detection_assignment_version,
        limit=safe_limit,
        sort=sort,
    )
    return TopContentResponse(
        available=True,
        status="available",
        items=[EngagementContentItem(**row) for row in rows],
    )
