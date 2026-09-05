from pathlib import Path
from typing import Any
from concurrent.futures import ThreadPoolExecutor
import json
import logging

from playwright.sync_api import TimeoutError as PlaywrightTimeoutError
from playwright.sync_api import sync_playwright

from app.config import settings
from app.contracts import AuthSessionImportRequest
from app.session_runtime import ROOT_DIR

LOGIN_FORM_SELECTOR = [
    'input[name="username"]',
    'input[name="password"]',
    'form[action*="/accounts/login"]',
]
CHALLENGE_SELECTOR = [
    'input[name="verificationCode"]',
    'input[name="security_code"]',
    'form[action*="challenge"]',
    'form[action*="checkpoint"]',
    '[href*="challenge"]',
    '[href*="checkpoint"]',
]

SESSION_NOT_FOUND = "SESSION_NOT_FOUND"
NEED_RELOGIN = "NEED_RELOGIN"
CHALLENGE_REQUIRED = "CHALLENGE_REQUIRED"
NETWORK_TIMEOUT = "NETWORK_TIMEOUT"
UNKNOWN_ERROR = "UNKNOWN_ERROR"
VALID = "VALID"
LOGIN_SESSION_SAVED = "LOGIN_SESSION_SAVED"
LOGIN_PENDING = "LOGIN_PENDING"
COOKIE_DOMAIN = ".instagram.com"
COOKIE_PATH = "/"
HTTP_ONLY_COOKIE_NAMES = {"sessionid"}
logger = logging.getLogger(__name__)


def _launch_browser(playwright, headless: bool):
    return playwright.chromium.launch(
        headless=headless,
        args=settings.playwright_launch_args,
    )


class InstagramAuthRuntime:
    def __init__(self) -> None:
        self.current_storage_state_path = settings.storage_state_path
        self.playwright = None
        self.browser = None
        self.context = None
        self.page = None
        self._executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="instagram-auth")

    @property
    def storage_state_file(self) -> Path:
        return ROOT_DIR / self.current_storage_state_path

    def set_storage_state_path(self, storage_state_path: str) -> dict[str, Any]:
        return self._run(self._set_storage_state_path, storage_state_path)

    def _set_storage_state_path(self, storage_state_path: str) -> dict[str, Any]:
        if self.current_storage_state_path != storage_state_path:
            self.current_storage_state_path = storage_state_path
            self._close_login_browser()
        return self.login_status_payload(status="ACCOUNT_SELECTED")

    def ensure_directories(self) -> None:
        self.storage_state_file.parent.mkdir(parents=True, exist_ok=True)

    def _locator_visible(self, selector: str) -> bool:
        if self.page is None:
            return False
        locator = self.page.locator(selector)
        count = locator.count()
        if count == 0:
            return False
        try:
            return locator.first.is_visible()
        except Exception:
            return False

    def _any_locator_visible(self, selectors: list[str]) -> bool:
        return any(self._locator_visible(selector) for selector in selectors)

    def detect_page_status(self) -> str:
        if self.page is None:
            raise ValueError("Login browser belum dijalankan.")

        self.page.wait_for_load_state("domcontentloaded", timeout=settings.playwright_timeout_ms)
        current_url = self.page.url.lower()
        if (
            "challenge" in current_url
            or "checkpoint" in current_url
            or self._any_locator_visible(CHALLENGE_SELECTOR)
        ):
            return CHALLENGE_REQUIRED

        if (
            "/accounts/login" in current_url
            or self._any_locator_visible(LOGIN_FORM_SELECTOR)
        ):
            return NEED_RELOGIN

        return VALID

    def start_login(self) -> dict[str, Any]:
        return self._run(self._start_login)

    def _start_login(self) -> dict[str, Any]:
        existing_session = self._check_saved_session()
        if existing_session.get("status") == VALID:
            return existing_session

        self._close_login_browser()
        self.ensure_directories()
        self.playwright = sync_playwright().start()
        self.browser = _launch_browser(self.playwright, headless=False)
        self.context = self.browser.new_context()
        self.page = self.context.new_page()
        self.page.set_default_timeout(settings.playwright_timeout_ms)
        self.page.goto("https://www.instagram.com/", wait_until="domcontentloaded")
        return self.login_status_payload(status=LOGIN_PENDING)

    def login_status_payload(self, status: str | None = None) -> dict[str, Any]:
        return {
            "status": status or (LOGIN_PENDING if self.page is not None else "IDLE"),
            "has_active_login_browser": self.page is not None,
            "session_state_available": self.storage_state_file.exists(),
            "current_url": self.page.url if self.page is not None else "",
            "storage_state_path": self.current_storage_state_path,
        }

    def get_login_status(self) -> dict[str, Any]:
        return self._run(self._get_login_status)

    def _get_login_status(self) -> dict[str, Any]:
        if self.page is None:
            return self._check_saved_session()
        try:
            status = self.detect_page_status()
        except PlaywrightTimeoutError:
            status = NETWORK_TIMEOUT
        except Exception:
            status = UNKNOWN_ERROR
        if status == VALID and self.context is not None:
            self.context.storage_state(path=str(self.storage_state_file))
            self._close_login_browser()
            return self.login_status_payload(status=LOGIN_SESSION_SAVED)
        return self.login_status_payload(status=status)

    def save_login_session(self) -> dict[str, Any]:
        return self._run(self._save_login_session)

    def _save_login_session(self) -> dict[str, Any]:
        if self.context is None or self.page is None:
            raise ValueError("Login browser belum dijalankan.")

        try:
            status = self.detect_page_status()
            if status == VALID:
                self.context.storage_state(path=str(self.storage_state_file))
                self._close_login_browser()
                return self.login_status_payload(status=LOGIN_SESSION_SAVED)
            if status == CHALLENGE_REQUIRED:
                return self.login_status_payload(status=CHALLENGE_REQUIRED)
            return self.login_status_payload(status=NEED_RELOGIN)
        except PlaywrightTimeoutError:
            return self.login_status_payload(status=NETWORK_TIMEOUT)
        except Exception:
            return self.login_status_payload(status=UNKNOWN_ERROR)

    def cancel_login(self) -> dict[str, Any]:
        return self._run(self._cancel_login)

    def _cancel_login(self) -> dict[str, Any]:
        self._close_login_browser()
        return self.login_status_payload(status="CANCELLED")

    def close_login_browser(self) -> None:
        self._run(self._close_login_browser)

    def _close_login_browser(self) -> None:
        try:
            if self.page is not None:
                try:
                    self.page.close()
                except Exception:
                    logger.exception("Failed to close Instagram login page.")
            if self.context is not None:
                try:
                    self.context.close()
                except Exception:
                    logger.exception("Failed to close Instagram login context.")
            if self.browser is not None:
                try:
                    self.browser.close()
                except Exception:
                    logger.exception("Failed to close Instagram login browser.")
            if self.playwright is not None:
                try:
                    self.playwright.stop()
                except Exception:
                    logger.exception("Failed to stop Instagram login Playwright.")
        finally:
            self.playwright = None
            self.browser = None
            self.context = None
            self.page = None

    def check_saved_session(self) -> dict[str, Any]:
        return self._run(self._check_saved_session)

    def import_session(self, payload: AuthSessionImportRequest) -> dict[str, Any]:
        return self._run(self._import_session, payload)

    def _import_session(self, payload: AuthSessionImportRequest) -> dict[str, Any]:
        cookies = self._normalize_imported_cookies(payload)
        self._close_login_browser()
        self.ensure_directories()
        with self.storage_state_file.open("w", encoding="utf-8") as handle:
            json.dump(
                {
                    "cookies": [
                        self._build_playwright_cookie(name, value)
                        for name, value in cookies.items()
                    ],
                    "origins": [],
                },
                handle,
            )

        result = self._check_saved_session()
        if result.get("status") == VALID:
            return {
                **result,
                "status": LOGIN_SESSION_SAVED,
                "imported_cookie_names": list(cookies.keys()),
            }
        return {
            **result,
            "imported_cookie_names": list(cookies.keys()),
        }

    def _check_saved_session(self) -> dict[str, Any]:
        if not self.storage_state_file.exists():
            return self.login_status_payload(status=SESSION_NOT_FOUND)

        playwright = None
        browser = None
        context = None
        try:
            playwright = sync_playwright().start()
            browser = _launch_browser(playwright, headless=True)
            context = browser.new_context(storage_state=str(self.storage_state_file))
            page = context.new_page()
            page.set_default_timeout(settings.playwright_timeout_ms)
            page.goto("https://www.instagram.com/", wait_until="domcontentloaded")
            status = self._detect_status_for_page(page)
            return self.login_status_payload(status=status)
        except PlaywrightTimeoutError:
            return self.login_status_payload(status=NETWORK_TIMEOUT)
        except Exception:
            return self.login_status_payload(status=UNKNOWN_ERROR)
        finally:
            if context is not None:
                try:
                    context.close()
                except Exception:
                    pass
            if browser is not None:
                try:
                    browser.close()
                except Exception:
                    pass
            if playwright is not None:
                try:
                    playwright.stop()
                except Exception:
                    pass

    def logout(self) -> dict[str, Any]:
        return self._run(self._logout)

    def _logout(self) -> dict[str, Any]:
        self._close_login_browser()
        if self.storage_state_file.exists():
            self.storage_state_file.unlink()
        return self.login_status_payload(status="LOGGED_OUT")

    def _run(self, fn, *args):
        future = self._executor.submit(fn, *args)
        return future.result()

    def _detect_status_for_page(self, page) -> str:
        original_page = self.page
        self.page = page
        try:
            return self.detect_page_status()
        finally:
            self.page = original_page

    def _normalize_imported_cookies(self, payload: AuthSessionImportRequest) -> dict[str, str]:
        cookies: dict[str, str] = {}
        if payload.cookie_header:
            cookies.update(self._parse_cookie_header(payload.cookie_header))
        if payload.cookies:
            cookies.update(
                {
                    str(name).strip(): str(value).strip()
                    for name, value in payload.cookies.items()
                    if str(name).strip() and str(value).strip()
                }
            )
        if payload.sessionid and payload.sessionid.strip():
            cookies["sessionid"] = payload.sessionid.strip()

        if not cookies.get("sessionid"):
            raise ValueError("Cookie sessionid wajib diisi untuk import session.")
        return cookies

    def _parse_cookie_header(self, cookie_header: str) -> dict[str, str]:
        cookies: dict[str, str] = {}
        for chunk in cookie_header.split(";"):
            part = chunk.strip()
            if not part or "=" not in part:
                continue
            name, value = part.split("=", 1)
            key = name.strip()
            normalized_value = value.strip()
            if key and normalized_value:
                cookies[key] = normalized_value
        return cookies

    def _build_playwright_cookie(self, name: str, value: str) -> dict[str, Any]:
        return {
            "name": name,
            "value": value,
            "domain": COOKIE_DOMAIN,
            "path": COOKIE_PATH,
            "expires": -1,
            "httpOnly": name in HTTP_ONLY_COOKIE_NAMES,
            "secure": True,
            "sameSite": "Lax",
        }


AUTH_RUNTIME = InstagramAuthRuntime()
