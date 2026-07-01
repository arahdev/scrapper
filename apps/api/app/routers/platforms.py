from fastapi import APIRouter

from app.schemas.platforms import SocialPlatformListResponse
from app.services.platform_store import list_social_platforms

router = APIRouter(prefix="/social-platforms", tags=["social-platforms"])


@router.get("", response_model=SocialPlatformListResponse)
def list_platforms(active_only: bool = True) -> SocialPlatformListResponse:
    return SocialPlatformListResponse(items=list_social_platforms(active_only=active_only))
