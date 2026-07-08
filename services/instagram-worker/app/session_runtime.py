import sys
from concurrent.futures import ThreadPoolExecutor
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


class SessionRuntime:
    def __init__(self) -> None:
        self._session = BrowserTableSession(
            BrowserSessionSettings(
                base_dir=ROOT_DIR,
                storage_state_path=settings.storage_state_path,
                playwright_timeout_ms=settings.playwright_timeout_ms,
            )
        )
        self._executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="instagram-session")

    def _run(self, func, *args, **kwargs):
        future = self._executor.submit(func, *args, **kwargs)
        return future.result()

    def status(self) -> dict:
        return self._run(self._session.status)

    def set_storage_state_path(self, storage_state_path: str) -> dict:
        return self._run(self._session.set_storage_state_path, storage_state_path)

    def close(self) -> None:
        self._run(self._session.close)

    def start_browser(self, headless: bool = True) -> dict:
        return self._run(self._session.start_browser, headless)

    def restart_browser(self, headless: bool = True) -> dict:
        return self._run(self._session.restart_browser, headless)

    def open(
        self,
        url: str,
        headless: bool = True,
        extraction_mode: str = "comment",
        extraction_profile: dict | None = None,
    ) -> dict:
        return self._run(
            self._session.open,
            url,
            headless,
            extraction_mode,
            extraction_profile,
        )

    def refresh(self) -> dict:
        return self._run(self._session.refresh)

    def next_candidate(self) -> dict:
        return self._run(self._session.next_candidate)

    def previous_candidate(self) -> dict:
        return self._run(self._session.previous_candidate)

    def preview(self, scroll_into_view: bool = True) -> dict:
        return self._run(self._session.preview, scroll_into_view)

    def find_next_buttons(self) -> dict:
        return self._run(self._session.find_next_buttons)

    def set_next_button(self, selector: str) -> dict:
        return self._run(self._session.set_next_button, selector)

    def click_next(self) -> dict:
        return self._run(self._session.click_next)

    def scroll_once(self, min_delay: float = 1.0, max_delay: float = 2.0) -> dict:
        return self._run(self._session.scroll_once, min_delay, max_delay)

    def set_extraction_mode(self, extraction_mode: str) -> dict:
        return self._run(self._session.set_extraction_mode, extraction_mode)

    def set_extraction_profile(self, extraction_profile: dict | None = None) -> dict:
        return self._run(self._session.set_extraction_profile, extraction_profile)


SESSION = SessionRuntime()
