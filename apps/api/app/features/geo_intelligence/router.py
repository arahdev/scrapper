from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Depends, Query

from app.features.geo_intelligence import service
from app.features.geo_intelligence.repository import GeoIntelligenceFilterParams
from app.features.geo_intelligence.schemas import (
    GeoContentsResponse,
    GeoIntelligenceSummary,
    GeoPointsResponse,
    GeoRegionLevel,
    GeoRegionsResponse,
)
from app.features.shared.response import ApiSuccessResponse, STANDARD_ERROR_RESPONSES
from app.response import success_response


router = APIRouter(
    prefix="/geo-intelligence",
    tags=["geo-intelligence"],
    responses=STANDARD_ERROR_RESPONSES,
)


def geo_intelligence_filters(
    start_date: date | None = Query(default=None),
    end_date: date | None = Query(default=None),
    platform: str | None = Query(default=None, max_length=50),
    primary_topic: str | None = Query(default=None, max_length=60),
    subtopic: str | None = Query(default=None, max_length=60),
    issue_id: int | None = Query(default=None, ge=1),
) -> GeoIntelligenceFilterParams:
    return service.build_filters(
        start_date=start_date,
        end_date=end_date,
        platform=platform,
        primary_topic=primary_topic,
        subtopic=subtopic,
        issue_id=issue_id,
    )


@router.get("/summary", response_model=ApiSuccessResponse[GeoIntelligenceSummary])
def get_geo_intelligence_summary(
    filters: GeoIntelligenceFilterParams = Depends(geo_intelligence_filters),
):
    return success_response(
        service.get_summary(filters),
        message="Ringkasan geo intelligence berhasil diambil.",
    )


@router.get("/regions", response_model=ApiSuccessResponse[GeoRegionsResponse])
def list_geo_intelligence_regions(
    level: GeoRegionLevel = Query(default="province"),
    limit: int = Query(default=50, ge=1, le=100),
    parent_code: str | None = Query(default=None, max_length=40),
    search: str | None = Query(default=None, max_length=120),
    filters: GeoIntelligenceFilterParams = Depends(geo_intelligence_filters),
):
    return success_response(
        service.list_regions(filters, level=level, limit=limit, parent_code=parent_code, search=search),
        message="Agregasi wilayah geo intelligence berhasil diambil.",
    )


@router.get("/contents", response_model=ApiSuccessResponse[GeoContentsResponse])
def list_geo_intelligence_contents(
    level: GeoRegionLevel = Query(default="province"),
    region_code: str = Query(min_length=1, max_length=40),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    filters: GeoIntelligenceFilterParams = Depends(geo_intelligence_filters),
):
    return success_response(
        service.list_contents(
            filters,
            level=level,
            region_code=region_code,
            page=page,
            page_size=page_size,
        ),
        message="Daftar konten wilayah geo intelligence berhasil diambil.",
    )


@router.get("/points", response_model=ApiSuccessResponse[GeoPointsResponse])
def list_geo_intelligence_points(
    limit: int = Query(default=500, ge=1, le=2000),
    north: float | None = Query(default=None, ge=-90, le=90),
    south: float | None = Query(default=None, ge=-90, le=90),
    east: float | None = Query(default=None, ge=-180, le=180),
    west: float | None = Query(default=None, ge=-180, le=180),
    filters: GeoIntelligenceFilterParams = Depends(geo_intelligence_filters),
):
    return success_response(
        service.list_points(
            filters,
            limit=limit,
            north=north,
            south=south,
            east=east,
            west=west,
        ),
        message="Titik geo intelligence berhasil diambil.",
    )
