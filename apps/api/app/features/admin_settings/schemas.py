from pydantic import BaseModel, Field


class AdminSettingsResponse(BaseModel):
    content_mature_hours: int = Field(ge=1, le=24)


class ContentMaturitySettingsUpdateRequest(BaseModel):
    content_mature_hours: int = Field(ge=1, le=24)
