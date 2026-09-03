from app.features.admin_settings.schemas import (
    AdminSettingsResponse,
    ContentMaturitySettingsUpdateRequest,
)
from app.repositories import app_settings_repository


def get_admin_settings() -> AdminSettingsResponse:
    return AdminSettingsResponse(**app_settings_repository.get_admin_settings())


def update_content_maturity_settings(
    payload: ContentMaturitySettingsUpdateRequest,
) -> AdminSettingsResponse:
    return AdminSettingsResponse(
        **app_settings_repository.update_content_mature_hours(payload.content_mature_hours)
    )
