from fastapi import APIRouter

from app.config import settings
from app.features.shared.response import ApiSuccessResponse, STANDARD_ERROR_RESPONSES
from app.response import success_response

router = APIRouter(tags=["health"], responses=STANDARD_ERROR_RESPONSES)


@router.get("/health", response_model=ApiSuccessResponse[dict[str, str]])
def health():
    return success_response(
        {
            "status": "ok",
            "environment": settings.app_env,
        },
        message="Health check berhasil.",
    )
