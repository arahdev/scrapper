from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, HttpUrl

JobStatus = Literal["queued", "running", "succeeded", "failed"]
ExtractionMode = Literal[
    "post",
    "caption",
    "comment",
    "profile",
]


class ScrapeJob(BaseModel):
    job_id: UUID
    service: Literal["instagram", "twitter", "threads"]
    target_url: HttpUrl
    status: JobStatus
    created_at: datetime
    extraction_mode: ExtractionMode = "comment"
    extraction_profile: dict[str, Any] | None = None
    execution_options: dict[str, Any] | None = None


class WorkerExecutionResult(BaseModel):
    job_id: UUID
    status: JobStatus
    result: dict[str, Any] | None = None
    error: str | None = None


class AuthSessionImportRequest(BaseModel):
    sessionid: str | None = None
    cookie_header: str | None = None
    cookies: dict[str, str] | None = None
