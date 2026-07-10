from app.features.shared.platforms import PlatformName
from app.repositories.platform_repository import require_social_platform


def get_worker_url(platform: PlatformName) -> str:
    return require_social_platform(platform).worker_url
