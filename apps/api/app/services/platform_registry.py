from app.schemas.platforms import PlatformName
from app.services.platform_store import require_social_platform


def get_worker_url(platform: PlatformName) -> str:
    return require_social_platform(platform).worker_url
