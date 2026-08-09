from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from typing import Any

from fastapi import HTTPException, status

from app.features.analytics import repository
from app.features.analytics.schemas import AnalyticsFilters, AnalyticsQuery

DEFAULT_RANGE_DAYS = 7
MAX_RANGE_DAYS = 90
MAX_TOP_LIMIT = 50


def resolve_filters(query: AnalyticsQuery) -> AnalyticsFilters:
    today = datetime.now(UTC).date()
    date_to = query.date_to or today
    date_from = query.date_from or (date_to - timedelta(days=DEFAULT_RANGE_DAYS - 1))
    if date_from > date_to:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="date_from tidak boleh lebih besar dari date_to.",
        )
    if (date_to - date_from).days + 1 > MAX_RANGE_DAYS:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Rentang tanggal maksimum {MAX_RANGE_DAYS} hari.",
        )
    return repository.build_filters(
        date_from=date_from,
        date_to=date_to,
        platform=query.platform,
        topic=query.topic,
        entity=query.entity,
        location=query.location,
        search=query.search,
    )


def get_overview(query: AnalyticsQuery) -> dict[str, Any]:
    return repository.get_overview(resolve_filters(query))


def get_public_landing_summary(query: AnalyticsQuery) -> dict[str, Any]:
    return repository.get_public_landing_summary(resolve_filters(query))


def get_topics(query: AnalyticsQuery, *, limit: int) -> dict[str, Any]:
    return repository.get_breakdown(resolve_filters(query), "topics", limit=_safe_limit(limit))


def get_entities(query: AnalyticsQuery, *, limit: int) -> dict[str, Any]:
    return repository.get_breakdown(resolve_filters(query), "entities", limit=_safe_limit(limit))


def get_locations(query: AnalyticsQuery, *, limit: int) -> dict[str, Any]:
    return repository.get_breakdown(resolve_filters(query), "locations", limit=_safe_limit(limit))


def get_sources(query: AnalyticsQuery, *, limit: int) -> dict[str, Any]:
    return repository.get_sources(resolve_filters(query), limit=_safe_limit(limit))


def get_engagement(query: AnalyticsQuery) -> dict[str, Any]:
    return repository.get_engagement(resolve_filters(query))


def _safe_limit(limit: int) -> int:
    return min(max(limit, 1), MAX_TOP_LIMIT)
