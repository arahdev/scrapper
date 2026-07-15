from app.config import settings
from app.features.shared.platforms import PlatformName
from app.repositories.platform_repository import require_social_platform


def get_worker_url(platform: PlatformName) -> str:
    if platform == "instagram":
        return settings.instagram_worker_url
    return require_social_platform(platform).worker_url


def list_worker_urls(platform: PlatformName) -> list[str]:
    if platform == "instagram":
        return settings.instagram_worker_url_list
    return [require_social_platform(platform).worker_url]
