from pathlib import Path
import unittest
from unittest.mock import patch

from instagram_scraper_core.browser_session import (
    BrowserSessionSettings,
    BrowserTableSession,
    _limit_rows,
)


class FakePage:
    def __init__(self, *, fail_close: bool = False) -> None:
        self.closed = False
        self.fail_close = fail_close
        self.timeout_ms = None

    def close(self) -> None:
        self.closed = True
        if self.fail_close:
            raise RuntimeError("page close failed")

    def set_default_timeout(self, timeout_ms: int) -> None:
        self.timeout_ms = timeout_ms


class FakeContext:
    def __init__(self, pages: list[FakePage] | None = None, *, fail_close: bool = False) -> None:
        self.pages = pages or []
        self.closed = False
        self.fail_close = fail_close

    def new_page(self) -> FakePage:
        page = self.pages.pop(0) if self.pages else FakePage()
        return page

    def close(self) -> None:
        self.closed = True
        if self.fail_close:
            raise RuntimeError("context close failed")


class FakeBrowser:
    def __init__(self, context: FakeContext) -> None:
        self.context = context
        self.new_context_calls = 0
        self.closed = False

    def new_context(self, **_kwargs):
        self.new_context_calls += 1
        return self.context

    def close(self) -> None:
        self.closed = True


class BrowserSessionMemoryLifecycleTests(unittest.TestCase):
    def _session(self) -> BrowserTableSession:
        return BrowserTableSession(
            BrowserSessionSettings(
                base_dir=Path("/tmp"),
                storage_state_path="missing-state.json",
                playwright_timeout_ms=1234,
                max_preview_rows=2,
            )
        )

    def test_recreates_page_without_recreating_browser_or_context(self) -> None:
        session = self._session()
        first_page = FakePage()
        second_page = FakePage()
        context = FakeContext([second_page])
        browser = FakeBrowser(context)
        session.browser = browser
        session.context = context
        session.page = first_page

        session.close_page()
        session._ensure_context_and_page()

        self.assertTrue(first_page.closed)
        self.assertIs(session.browser, browser)
        self.assertIs(session.context, context)
        self.assertIs(session.page, second_page)
        self.assertEqual(second_page.timeout_ms, 1234)
        self.assertEqual(browser.new_context_calls, 0)
        self.assertFalse(context.closed)

    def test_page_cleanup_swallows_close_error_and_drops_reference(self) -> None:
        session = self._session()
        page = FakePage(fail_close=True)
        session.page = page

        with patch("instagram_scraper_core.browser_session.logger.exception"):
            session.close_page()

        self.assertTrue(page.closed)
        self.assertIsNone(session.page)

    def test_context_cleanup_continues_when_page_or_context_close_fails(self) -> None:
        session = self._session()
        page = FakePage(fail_close=True)
        context = FakeContext(fail_close=True)
        session.page = page
        session.context = context

        with patch("instagram_scraper_core.browser_session.logger.exception"):
            session.close()

        self.assertTrue(page.closed)
        self.assertTrue(context.closed)
        self.assertIsNone(session.page)
        self.assertIsNone(session.context)

    def test_preview_rows_are_capped_without_mutating_processing_rows(self) -> None:
        rows = [{"id": 1}, {"id": 2}, {"id": 3}]

        self.assertEqual(_limit_rows(rows, 2), [{"id": 1}, {"id": 2}])
        self.assertEqual(rows, [{"id": 1}, {"id": 2}, {"id": 3}])


if __name__ == "__main__":
    unittest.main()
