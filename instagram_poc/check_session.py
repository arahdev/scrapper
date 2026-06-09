import asyncio
import hashlib
import json
import random
import re
from collections.abc import Iterable
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional, Tuple

from playwright.async_api import Browser, BrowserContext, Page, Playwright, TimeoutError, async_playwright

from config import (
    BASE_DIR,
    HEADLESS_SCRAPE,
    MAX_DELAY_SECONDS,
    MIN_DELAY_SECONDS,
    OUTPUT_DIR,
    PLAYWRIGHT_TIMEOUT_MS,
    STORAGE_STATE_PATH,
)

# Minimal selectors needed only to detect whether Instagram requires login or challenge.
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
SELECTOR_CHANGED = "SELECTOR_CHANGED"
NETWORK_TIMEOUT = "NETWORK_TIMEOUT"
UNKNOWN_ERROR = "UNKNOWN_ERROR"
VALID = "VALID"


def ensure_directories() -> None:
    (BASE_DIR / "storage" / "instagram").mkdir(parents=True, exist_ok=True)
    (BASE_DIR / OUTPUT_DIR).mkdir(parents=True, exist_ok=True)


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


async def random_delay() -> None:
    await asyncio.sleep(random.uniform(MIN_DELAY_SECONDS, MAX_DELAY_SECONDS))


def extract_shortcode_from_url(url: str) -> str:
    match = re.search(r"/(?:p|reel)/([^/?#]+)/?", url)
    return match.group(1) if match else ""


def create_comment_uid(post_url: str, username: str, text: str, commented_at: str) -> str:
    raw = f"{post_url}|{username}|{text}|{commented_at}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def save_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as fh:
        json.dump(data, fh, ensure_ascii=False, indent=2)


def storage_state_path() -> Path:
    return BASE_DIR / STORAGE_STATE_PATH


def output_path(filename: str) -> Path:
    return BASE_DIR / OUTPUT_DIR / filename


def session_exists() -> bool:
    return storage_state_path().exists()


async def build_browser_context(headless: bool = HEADLESS_SCRAPE) -> Tuple[Playwright, Browser, BrowserContext]:
    ensure_directories()
    playwright = await async_playwright().start()
    browser = await playwright.chromium.launch(headless=headless)
    context = await browser.new_context(storage_state=str(storage_state_path()))
    return playwright, browser, context


def resolve_headless_from_args(args: list[str]) -> bool:
    return False if "--headed" in args else HEADLESS_SCRAPE


async def close_browser(playwright: Optional[Playwright], browser: Optional[Browser]) -> None:
    if browser is not None:
        await browser.close()
    if playwright is not None:
        await playwright.stop()


async def locator_visible(page: Page, selector: str) -> bool:
    locator = page.locator(selector)
    count = await locator.count()
    if count == 0:
        return False
    try:
        return await locator.first.is_visible()
    except Exception:
        return False


async def any_locator_visible(page: Page, selectors: str | Iterable[str]) -> bool:
    if isinstance(selectors, str):
        selectors = [selectors]

    for selector in selectors:
        try:
            if await locator_visible(page, selector):
                return True
        except Exception:
            continue

    return False


async def detect_page_status(page: Page) -> str:
    await page.wait_for_load_state("domcontentloaded", timeout=PLAYWRIGHT_TIMEOUT_MS)
    await random_delay()

    current_url = page.url.lower()
    if (
        "challenge" in current_url
        or "checkpoint" in current_url
        or await any_locator_visible(page, CHALLENGE_SELECTOR)
    ):
        return CHALLENGE_REQUIRED

    if (
        "/accounts/login" in current_url
        or await any_locator_visible(page, LOGIN_FORM_SELECTOR)
    ):
        return NEED_RELOGIN

    return VALID


async def check_instagram_session() -> str:
    if not session_exists():
        return SESSION_NOT_FOUND

    playwright: Optional[Playwright] = None
    browser: Optional[Browser] = None
    try:
        playwright, browser, context = await build_browser_context()
        page = await context.new_page()
        page.set_default_timeout(PLAYWRIGHT_TIMEOUT_MS)
        await page.goto("https://www.instagram.com/", wait_until="domcontentloaded")
        status = await detect_page_status(page)
        await context.close()
        return status
    except TimeoutError:
        return NETWORK_TIMEOUT
    except Exception:
        return UNKNOWN_ERROR
    finally:
        await close_browser(playwright, browser)


async def main() -> None:
    status = await check_instagram_session()
    print(status)


if __name__ == "__main__":
    asyncio.run(main())
