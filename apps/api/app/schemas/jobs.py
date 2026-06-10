from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, HttpUrl

from app.schemas.platforms import PlatformName

JobStatus = Literal["queued", "running", "succeeded", "failed"]
ServiceName = PlatformName
ExtractionMode = Literal[
    "generic",
    "instagram_profile_posts",
    "instagram_post_captions",
]


class JobCreateRequest(BaseModel):
    account_id: UUID
    extraction_config_id: UUID | None = None
    service: ServiceName
    target_url: HttpUrl
    extraction_mode: ExtractionMode = "generic"


class JobResponse(BaseModel):
    job_id: UUID
    service: ServiceName
    status: JobStatus
    target_url: str
    created_at: datetime
    updated_at: datetime | None = None
    result: dict[str, Any] | None = None
    error: str | None = None
    extraction_mode: ExtractionMode = "generic"


class JobListResponse(BaseModel):
    items: list[JobResponse]


class JobExecutionResponse(BaseModel):
    job: JobResponse
