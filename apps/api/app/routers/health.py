from fastapi import APIRouter

from app.config import settings
from app.response import success_response

router = APIRouter(tags=["health"])


@router.get("/health")
def health():
    return success_response(
        {
            "status": "ok",
            "environment": settings.app_env,
        },
        message="Health check berhasil.",
    )
