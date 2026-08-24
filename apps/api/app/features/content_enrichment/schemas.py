from __future__ import annotations

from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, Field

from app.features.shared.platforms import PlatformName


ContentEnrichmentStatus = Literal["PENDING", "PROCESSING", "DONE", "FAILED", "SKIPPED"]
GeoNormalizationStatus = Literal[
    "MATCHED",
    "PARTIAL_MATCH",
    "AMBIGUOUS",
    "UNRESOLVED",
    "FOREIGN",
    "MULTI_LOCATION",
    "NOT_GEOGRAPHIC",
    "ERROR",
]


class ContentEnrichmentRunRequest(BaseModel):
    platform: PlatformName = "instagram"
    batch_count: int = Field(default=1, ge=1, le=20)
    batch_size: int = Field(default=10, ge=1, le=100)


class ContentEnrichmentSummary(BaseModel):
    eligible_content_count: int
    pending_count: int
    processing_count: int
    done_count: int
    skipped_count: int
    failed_count: int


class GeoNormalizationItem(BaseModel):
    status: GeoNormalizationStatus
    canonical_name: str | None = None
    match_method: str | None = None
    match_score: float | None = None
    map_resolution: str | None = None
    coordinate_source: str | None = None
    coordinate_accuracy: str | None = None
    country: str | None = None
    province: str | None = None
    regency: str | None = None
    district: str | None = None
    village: str | None = None
    latitude: float | None = None
    longitude: float | None = None
    normalizer_version: str
    processed_at: datetime | None = None


class ContentEnrichmentItem(BaseModel):
    social_content_id: int
    enrichment_status: ContentEnrichmentStatus
    should_enrich: bool | None = None
    skip_reason: str | None = None
    primary_topic: str | None = None
    subtopic: str | None = None
    main_entity: str | None = None
    main_event: str | None = None
    location: str | None = None
    location_context: str | None = None
    event_date: date | None = None
    error_message: str | None = None
    processed_at: datetime | None = None
    caption_clean: str | None = None
    geo_normalization: GeoNormalizationItem | None = None


class ContentEnrichmentRunResponse(BaseModel):
    platform: PlatformName
    provider: str
    model: str
    prompt_version: str
    requested_batches: int
    batch_size: int
    batches_started: int
    processed: int
    enriched: int
    skipped: int
    failed: int
    remaining_candidates: int
    candidates_found: int | None = None
    processable_candidates: int | None = None
    deferred_candidates: int | None = None
    summary: ContentEnrichmentSummary
    recent_items: list[ContentEnrichmentItem]


class ContentEnrichmentStatusResponse(BaseModel):
    platform: PlatformName
    provider: str
    model: str
    prompt_version: str
    summary: ContentEnrichmentSummary
    recent_items: list[ContentEnrichmentItem]


class ContentEnrichmentDispatchResponse(ContentEnrichmentStatusResponse):
    task_id: str
    queued: bool = True
    requested_batches: int
    batch_size: int
