import sys
from pathlib import Path


def _discover_root_dir() -> Path:
    current = Path(__file__).resolve()
    for parent in current.parents:
        candidate = parent / "packages" / "python" / "instagram_scraper_core" / "src"
        if candidate.exists():
            return parent
    raise RuntimeError("Unable to locate monorepo root for instagram_scraper_core.")


ROOT_DIR = _discover_root_dir()
SHARED_SRC = ROOT_DIR / "packages" / "python" / "instagram_scraper_core" / "src"

if str(SHARED_SRC) not in sys.path:
    sys.path.insert(0, str(SHARED_SRC))

from instagram_scraper_core import BrowserSessionSettings, BrowserTableSession

from app.config import settings


SESSION = BrowserTableSession(
    BrowserSessionSettings(
        base_dir=ROOT_DIR / "instagram_poc",
        storage_state_path=settings.storage_state_path,
        playwright_timeout_ms=settings.playwright_timeout_ms,
    )
)
