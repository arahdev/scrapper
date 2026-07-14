from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, HttpUrl

from app.features.shared.platforms import PlatformName

JobStatus = Literal["queued", "running", "succeeded", "failed"]
ServiceName = PlatformName
ExtractionMode = Literal[
    "post",
    "caption",
    "comment",
    "profile",
]


class JobCreateRequest(BaseModel):
    account_id: UUID
    extraction_config_id: UUID | None = None
    service: ServiceName
    target_url: HttpUrl
    extraction_mode: ExtractionMode = "comment"


class JobResponse(BaseModel):
    job_id: UUID
    service: ServiceName
    status: JobStatus
    assigned_worker: str | None = None
    target_url: str
    created_at: datetime
    updated_at: datetime | None = None
    result: dict[str, Any] | None = None
    error: str | None = None
    extraction_mode: ExtractionMode = "comment"


class JobListResponse(BaseModel):
    items: list[JobResponse]


class JobExecutionResponse(BaseModel):
    job: JobResponse


class ExtractionJobDetailResponse(BaseModel):
    job_id: UUID
    job_type: str
    status: str
    assigned_worker: str | None = None
    started_at: datetime | None = None
    finished_at: datetime | None = None
    duration: str | None = None


class ExtractionJobDetailListResponse(BaseModel):
    items: list[ExtractionJobDetailResponse]
    page: int
    page_size: int
    total_items: int
    total_pages: int
