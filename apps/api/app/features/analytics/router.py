from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Depends, Query, Response

from app.features.analytics import service
from app.features.analytics.schemas import (
    AnalyticsBreakdownResponse,
    AnalyticsEngagementResponse,
    AnalyticsOverviewResponse,
    AnalyticsQuery,
    AnalyticsSourcesResponse,
    PublicLandingSummaryResponse,
    TimeSeriesGranularity,
)
from app.features.shared.response import ApiSuccessResponse, STANDARD_ERROR_RESPONSES
from app.response import success_response

router = APIRouter(prefix="/analytics", tags=["analytics"], responses=STANDARD_ERROR_RESPONSES)
public_router = APIRouter(prefix="/public", tags=["public-portal"], responses=STANDARD_ERROR_RESPONSES)


def analytics_query(
    date_from: date | None = Query(default=None),
    date_to: date | None = Query(default=None),
    platform: str | None = Query(default=None, max_length=50),
    topic: str | None = Query(default=None, max_length=60),
    entity: str | None = Query(default=None, max_length=180),
    location: str | None = Query(default=None, max_length=180),
    search: str | None = Query(default=None, max_length=120),
) -> AnalyticsQuery:
    return AnalyticsQuery(
        date_from=date_from,
        date_to=date_to,
        platform=platform,
        topic=topic,
        entity=entity,
        location=location,
        search=search,
    )


@router.get("/overview", response_model=ApiSuccessResponse[AnalyticsOverviewResponse])
def overview(query: AnalyticsQuery = Depends(analytics_query)) -> Response:
    return success_response(service.get_overview(query), message="Overview analytics berhasil diambil.")


@public_router.get("/landing-summary", response_model=ApiSuccessResponse[PublicLandingSummaryResponse])
def landing_summary(query: AnalyticsQuery = Depends(analytics_query)) -> Response:
    return success_response(service.get_public_landing_summary(query), message="Ringkasan landing berhasil diambil.")


@router.get("/topics", response_model=ApiSuccessResponse[AnalyticsBreakdownResponse])
def topics(
    query: AnalyticsQuery = Depends(analytics_query),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
) -> Response:
    return success_response(service.get_topics(query, page=page, page_size=page_size), message="Topik analytics berhasil diambil.")


@router.get("/entities", response_model=ApiSuccessResponse[AnalyticsBreakdownResponse])
def entities(
    query: AnalyticsQuery = Depends(analytics_query),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
) -> Response:
    return success_response(service.get_entities(query, page=page, page_size=page_size), message="Entity analytics berhasil diambil.")


@router.get("/locations", response_model=ApiSuccessResponse[AnalyticsBreakdownResponse])
def locations(
    query: AnalyticsQuery = Depends(analytics_query),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
) -> Response:
    return success_response(service.get_locations(query, page=page, page_size=page_size), message="Lokasi analytics berhasil diambil.")


@router.get("/sources", response_model=ApiSuccessResponse[AnalyticsSourcesResponse])
def sources(
    query: AnalyticsQuery = Depends(analytics_query),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
) -> Response:
    return success_response(service.get_sources(query, page=page, page_size=page_size), message="Source analytics berhasil diambil.")


@router.get("/engagement", response_model=ApiSuccessResponse[AnalyticsEngagementResponse])
def engagement(
    query: AnalyticsQuery = Depends(analytics_query),
    granularity: TimeSeriesGranularity = Query(default="day"),
) -> Response:
    return success_response(
        service.get_engagement(query, granularity=granularity),
        message="Engagement analytics berhasil diambil.",
    )
