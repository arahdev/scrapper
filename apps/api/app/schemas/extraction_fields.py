from typing import Literal

from pydantic import BaseModel


ExtractionFieldTable = Literal["social_contents", "social_comments"]


class ExtractionFieldOptionResponse(BaseModel):
    table: ExtractionFieldTable
    column: str
    label: str


class ExtractionFieldOptionListResponse(BaseModel):
    items: list[ExtractionFieldOptionResponse]
