from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel

from app.schemas.platforms import PlatformName

ExtractionMode = Literal[
    "generic",
    "instagram_profile_posts",
    "instagram_post_captions",
]


class ExtractionConfigColumn(BaseModel):
    source_path: str
    label: str


class ExtractionConfigCreateRequest(BaseModel):
    platform: PlatformName = "instagram"
    name: str
    extraction_mode: ExtractionMode
    candidate_selector: str
    next_button_selector: str | None = None
    columns: list[ExtractionConfigColumn]


class ExtractionConfigResponse(BaseModel):
    id: UUID
    platform: PlatformName = "instagram"
    name: str
    extraction_mode: ExtractionMode
    candidate_selector: str
    next_button_selector: str | None = None
    columns: list[ExtractionConfigColumn]
    created_at: datetime
    updated_at: datetime


class ExtractionConfigListResponse(BaseModel):
    items: list[ExtractionConfigResponse]
