import asyncio
from pathlib import Path

from playwright.async_api import async_playwright

from config import BASE_DIR, PLAYWRIGHT_TIMEOUT_MS, STORAGE_STATE_PATH
from check_session import (
    CHALLENGE_REQUIRED,
    NEED_RELOGIN,
    VALID,
    detect_page_status,
    ensure_directories,
)


async def main() -> None:
    ensure_directories()
    storage_path = BASE_DIR / STORAGE_STATE_PATH

    async with async_playwright() as pw:
        browser = await pw.chromium.launch(headless=False)
        context = await browser.new_context()
        page = await context.new_page()
        page.set_default_timeout(PLAYWRIGHT_TIMEOUT_MS)

        await page.goto("https://www.instagram.com/", wait_until="domcontentloaded")

        print("Silakan login manual di browser Instagram yang terbuka.")
        print("Setelah selesai login, kembali ke terminal lalu tekan Enter.")

        loop = asyncio.get_running_loop()
        await loop.run_in_executor(None, input)

        status = await detect_page_status(page)
        if status == VALID:
            await context.storage_state(path=str(storage_path))
            print("LOGIN_SESSION_SAVED")
        elif status == CHALLENGE_REQUIRED:
            print("CHALLENGE_REQUIRED")
        else:
            print(NEED_RELOGIN)

        await browser.close()


if __name__ == "__main__":
    asyncio.run(main())
