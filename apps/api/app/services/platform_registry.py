from app.config import settings
from app.schemas.platforms import PlatformName


def get_worker_url(platform: PlatformName) -> str:
    registry = {
        "instagram": settings.instagram_worker_url,
        "twitter": settings.twitter_worker_url,
        "threads": settings.threads_worker_url,
    }
    return registry[platform]
