from fastapi import APIRouter, Depends

from app.features.admin_settings.schemas import (
    AdminSettingsResponse,
    ContentMaturitySettingsUpdateRequest,
)
from app.features.admin_settings.service import (
    get_admin_settings as get_admin_settings_service,
    update_content_maturity_settings as update_content_maturity_settings_service,
)
from app.features.auth.dependencies import require_admin_user
from app.features.shared.response import ApiSuccessResponse, STANDARD_ERROR_RESPONSES
from app.response import success_response

router = APIRouter(
    prefix="/admin/settings",
    tags=["admin-settings"],
    responses=STANDARD_ERROR_RESPONSES,
    dependencies=[Depends(require_admin_user)],
)


@router.get("", response_model=ApiSuccessResponse[AdminSettingsResponse])
def get_admin_settings():
    return success_response(
        get_admin_settings_service(),
        message="Admin settings berhasil diambil.",
    )


@router.put("/content-maturity", response_model=ApiSuccessResponse[AdminSettingsResponse])
def update_content_maturity_settings(payload: ContentMaturitySettingsUpdateRequest):
    return success_response(
        update_content_maturity_settings_service(payload),
        message="Content maturity setting berhasil diperbarui.",
    )
