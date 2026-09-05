import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from pathlib import Path
import threading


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
                max_preview_rows=settings.preview_row_limit,
            )
        )
        self._executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="instagram-session")
        self._state_lock = threading.Lock()
        self._queued_tasks = 0
        self._active_action: str | None = None
        self._action_started_at: datetime | None = None
        self._last_completed_at: datetime | None = None
        self._last_error: str | None = None
        self._last_status: dict = {
            "has_browser": False,
            "has_context": False,
            "has_page": False,
            "url": "",
            "title": "",
            "candidate_count": 0,
            "active_index": 0,
            "next_button_selector": "",
            "session_state_available": False,
            "extraction_mode": "comment",
            "storage_state_path": settings.storage_state_path,
            "has_extraction_profile": False,
            "headless": True,
        }

    def _session_snapshot(self) -> dict:
        snapshot = self._session.status()
        with self._state_lock:
            self._last_status = dict(snapshot)
        return snapshot

    def _with_runtime_state(self, payload: dict | None = None) -> dict:
        with self._state_lock:
            runtime_state = {
                "worker_name": settings.worker_name,
                "worker_busy": self._active_action is not None,
                "worker_queued_tasks": self._queued_tasks,
                "worker_current_action": self._active_action,
                "worker_action_started_at": (
                    self._action_started_at.isoformat() if self._action_started_at is not None else None
                ),
                "worker_last_completed_at": (
                    self._last_completed_at.isoformat() if self._last_completed_at is not None else None
                ),
                "worker_last_error": self._last_error,
                "worker_queue_depth": self._queued_tasks + (1 if self._active_action is not None else 0),
            }
            status_snapshot = dict(self._last_status)
        merged = status_snapshot
        if payload:
            merged.update(payload)
        merged.update(runtime_state)
        return merged

    def _run(self, action_name: str, func, *args, **kwargs):
        with self._state_lock:
            self._queued_tasks += 1

        def wrapped():
            with self._state_lock:
                self._queued_tasks -= 1
                self._active_action = action_name
                self._action_started_at = datetime.now(UTC)
                self._last_error = None
            try:
                result = func(*args, **kwargs)
                self._session_snapshot()
                with self._state_lock:
                    self._last_completed_at = datetime.now(UTC)
                return result
            except Exception as exc:
                with self._state_lock:
                    self._last_completed_at = datetime.now(UTC)
                    self._last_error = str(exc)
                raise
            finally:
                with self._state_lock:
                    self._active_action = None
                    self._action_started_at = None

        future = self._executor.submit(wrapped)
        result = future.result()
        return self._with_runtime_state(result if isinstance(result, dict) else None)

    def status(self) -> dict:
        return self._with_runtime_state()

    def set_storage_state_path(self, storage_state_path: str) -> dict:
        return self._run("set_storage_state_path", self._session.set_storage_state_path, storage_state_path)

    def close(self) -> None:
        self._run("close", self._session.close)

    def close_page(self) -> None:
        self._run("close_page", self._session.close_page)

    def start_browser(self, headless: bool = True) -> dict:
        return self._run("start_browser", self._session.start_browser, headless)

    def restart_browser(self, headless: bool = True) -> dict:
        return self._run("restart_browser", self._session.restart_browser, headless)

    def open(
        self,
        url: str,
        headless: bool = True,
        extraction_mode: str = "comment",
        extraction_profile: dict | None = None,
    ) -> dict:
        return self._run(
            "open",
            self._session.open,
            url,
            headless,
            extraction_mode,
            extraction_profile,
        )

    def refresh(self, scroll_into_view: bool = True) -> dict:
        return self._run("refresh", self._session.refresh, scroll_into_view)

    def next_candidate(self) -> dict:
        return self._run("next_candidate", self._session.next_candidate)

    def previous_candidate(self) -> dict:
        return self._run("previous_candidate", self._session.previous_candidate)

    def preview(self, scroll_into_view: bool = True) -> dict:
        return self._run("preview", self._session.preview, scroll_into_view)

    def find_next_buttons(self) -> dict:
        return self._run("find_next_buttons", self._session.find_next_buttons)

    def set_next_button(self, selector: str) -> dict:
        return self._run("set_next_button", self._session.set_next_button, selector)

    def click_next(self) -> dict:
        return self._run("click_next", self._session.click_next)

    def scroll_once(self, min_delay: float = 1.0, max_delay: float = 2.0) -> dict:
        return self._run("scroll_once", self._session.scroll_once, min_delay, max_delay)

    def set_extraction_mode(self, extraction_mode: str) -> dict:
        return self._run("set_extraction_mode", self._session.set_extraction_mode, extraction_mode)

    def set_extraction_profile(self, extraction_profile: dict | None = None) -> dict:
        return self._run(
            "set_extraction_profile",
            self._session.set_extraction_profile,
            extraction_profile,
        )


SESSION = SessionRuntime()
