from fastapi import APIRouter

from app.response import success_response
from app.schemas.platforms import SocialPlatformListResponse
from app.schemas.response import ApiSuccessResponse, STANDARD_ERROR_RESPONSES
from app.repositories.platform_repository import list_social_platforms

router = APIRouter(prefix="/social-platforms", tags=["social-platforms"], responses=STANDARD_ERROR_RESPONSES)


@router.get("", response_model=ApiSuccessResponse[SocialPlatformListResponse])
def list_platforms(active_only: bool = True):
    return success_response(
        SocialPlatformListResponse(items=list_social_platforms(active_only=active_only)),
        message="Daftar platform berhasil diambil.",
    )
