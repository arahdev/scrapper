import random
import re
import threading
import time
import logging
from collections import Counter
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Literal
from zoneinfo import ZoneInfo

from playwright.sync_api import TimeoutError as PlaywrightTimeoutError
from playwright.sync_api import sync_playwright

logger = logging.getLogger(__name__)

ExtractionMode = Literal[
    "comment",
    "post",
    "caption",
    "profile",
]

JAKARTA_TIMEZONE = ZoneInfo("Asia/Jakarta")


@dataclass(slots=True)
class BrowserSessionSettings:
    base_dir: Path
    storage_state_path: str
    playwright_timeout_ms: int = 30000
    max_preview_rows: int | None = 100
    max_candidates: int = 8
    max_columns: int = 16


class BrowserTableSession:
    def __init__(self, settings: BrowserSessionSettings) -> None:
        self.settings = settings
        self._lock = threading.RLock()
        self.current_storage_state_path = settings.storage_state_path
        self.playwright = None
        self.browser = None
        self.context = None
        self.page = None
        self.url = ""
        self.title = ""
        self.headless = True
        self.candidates: list[dict[str, Any]] = []
        self.active_index = 0
        self.next_button_selector = ""
        self.last_scroll_result: dict[str, Any] | None = None
        self.extraction_mode: ExtractionMode = "comment"
        self.current_extraction_profile: dict[str, Any] | None = None
        self._scan_script = self._build_scan_script()

    def _launch_browser(self):
        return self.playwright.chromium.launch(
            headless=self.headless,
            args=[
                "--no-sandbox",
                "--disable-dev-shm-usage",
            ],
        )

    def status(self) -> dict[str, Any]:
        with self._lock:
            return {
                "has_browser": self.browser is not None,
                "has_context": self.context is not None,
                "has_page": self.page is not None,
                "url": self.url,
                "title": self.title,
                "candidate_count": len(self.candidates),
                "active_index": self.active_index,
                "next_button_selector": self.next_button_selector,
                "session_state_available": self.storage_state_file.exists(),
                "extraction_mode": self.extraction_mode,
                "storage_state_path": self.current_storage_state_path,
                "has_extraction_profile": self.current_extraction_profile is not None,
                "headless": self.headless,
            }

    @property
    def storage_state_file(self) -> Path:
        return self.settings.base_dir / self.current_storage_state_path

    def set_storage_state_path(self, storage_state_path: str) -> dict[str, Any]:
        with self._lock:
            if self.current_storage_state_path == storage_state_path:
                return self.status()
            self.current_storage_state_path = storage_state_path
            if self.browser is not None:
                self.close()
            return self.status()

    def close(self) -> None:
        with self._lock:
            self._discard_context_and_page()
            self._teardown_browser()

    def close_page(self) -> None:
        with self._lock:
            self._close_page()

    def start_browser(self, headless: bool = True) -> dict[str, Any]:
        with self._lock:
            requested_headless = bool(headless)
            if self.browser is not None:
                if self.headless != requested_headless:
                    raise ValueError(
                        "Chromium sudah berjalan dengan mode headless berbeda. Gunakan restart chromium."
                    )
                return self.status()

            self.headless = requested_headless
            self.playwright = sync_playwright().start()
            self.browser = self._launch_browser()
            return self.status()

    def restart_browser(self, headless: bool = True) -> dict[str, Any]:
        with self._lock:
            self._discard_context_and_page()
            self._teardown_browser()
            self.headless = bool(headless)
            self.playwright = sync_playwright().start()
            self.browser = self._launch_browser()
            return self.status()

    def _teardown_browser(self) -> None:
        try:
            if self.browser is not None:
                try:
                    self.browser.close()
                except Exception:
                    logger.exception("Failed to close Chromium browser.")
            if self.playwright is not None:
                try:
                    self.playwright.stop()
                except Exception:
                    logger.exception("Failed to stop Playwright.")
        finally:
            self.playwright = None
            self.browser = None
            self.context = None
            self.page = None

    def _clear_page_state(self) -> None:
        self.url = ""
        self.title = ""
        self.candidates = []
        self.active_index = 0
        self.next_button_selector = ""
        self.last_scroll_result = None
        self.extraction_mode = "comment"
        self.current_extraction_profile = None

    def _close_page(self) -> None:
        try:
            if self.page is not None:
                try:
                    self.page.close()
                except Exception:
                    logger.exception("Failed to close Chromium page.")
        finally:
            self.page = None
            self._clear_page_state()

    def _discard_context_and_page(self) -> None:
        try:
            self._close_page()
            if self.context is not None:
                try:
                    self.context.close()
                except Exception:
                    logger.exception("Failed to close Chromium context.")
        finally:
            self.context = None
            self.page = None
            self._clear_page_state()

    def _ensure_browser(self, headless: bool | None = None) -> None:
        requested_headless = self.headless if headless is None else bool(headless)
        if self.browser is None:
            self.headless = requested_headless
            self.playwright = sync_playwright().start()
            self.browser = self._launch_browser()
            return

        if headless is not None and self.headless != requested_headless:
            self._discard_context_and_page()
            self._teardown_browser()
            self.headless = requested_headless
            self.playwright = sync_playwright().start()
            self.browser = self._launch_browser()

    def _ensure_context_and_page(self) -> None:
        if self.browser is None:
            raise ValueError("Chromium belum dijalankan.")

        if self.context is not None and self.page is not None:
            return

        if self.context is None and self.storage_state_file.exists():
            self.context = self.browser.new_context(
                storage_state=str(self.storage_state_file)
            )
        elif self.context is None:
            self.context = self.browser.new_context()

        if self.page is None:
            self.page = self.context.new_page()
            self.page.set_default_timeout(self.settings.playwright_timeout_ms)

    def open(
        self,
        url: str,
        headless: bool = True,
        extraction_mode: ExtractionMode = "comment",
        extraction_profile: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        with self._lock:
            self._ensure_browser(headless=headless)
            self._ensure_context_and_page()
            self._clear_page_state()
            self.extraction_mode = _validate_extraction_mode(extraction_mode)
            self.current_extraction_profile = extraction_profile or None
            self.next_button_selector = _clean_value(
                (self.current_extraction_profile or {}).get("next_button_selector")
            )
            self.page.goto(url, wait_until="domcontentloaded")
            self._wait_ready()
            self.url = self.page.url
            self.title = self.page.title()
            preferred_selector = _clean_value(
                (self.current_extraction_profile or {}).get("candidate_selector")
            )
            self._scan_candidates(preferred_selector=preferred_selector)
            return self.preview()

    def set_extraction_mode(self, extraction_mode: ExtractionMode) -> dict[str, Any]:
        with self._lock:
            self.extraction_mode = _validate_extraction_mode(extraction_mode)
            if self.page is None:
                return {
                    "extraction_mode": self.extraction_mode,
                    "has_page": False,
                }
            return self.preview(scroll_into_view=False)

    def set_extraction_profile(
        self,
        extraction_profile: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        with self._lock:
            self.current_extraction_profile = extraction_profile or None
            self.next_button_selector = _clean_value(
                (self.current_extraction_profile or {}).get("next_button_selector")
            )
            if self.page is None:
                return {
                    "has_page": False,
                    "has_extraction_profile": self.current_extraction_profile is not None,
                    "next_button_selector": self.next_button_selector,
                }
            preferred_selector = _clean_value(
                (self.current_extraction_profile or {}).get("candidate_selector")
            )
            self._scan_candidates(preferred_selector=preferred_selector or self._active_selector())
            return self.preview(scroll_into_view=False)

    def next_candidate(self) -> dict[str, Any]:
        with self._lock:
            self._ensure_page()
            if not self.candidates:
                raise ValueError("Tidak ada kandidat area yang tersedia.")
            self.active_index = (self.active_index + 1) % len(self.candidates)
            return self.preview()

    def previous_candidate(self) -> dict[str, Any]:
        with self._lock:
            self._ensure_page()
            if not self.candidates:
                raise ValueError("Tidak ada kandidat area yang tersedia.")
            self.active_index = (self.active_index - 1) % len(self.candidates)
            return self.preview()

    def refresh(self, scroll_into_view: bool = True) -> dict[str, Any]:
        with self._lock:
            self._ensure_page()
            self._wait_ready()
            self._scan_candidates(preferred_selector=self._active_selector())
            return self._preview_payload(scroll_into_view=scroll_into_view)

    def preview(self, scroll_into_view: bool = True) -> dict[str, Any]:
        with self._lock:
            return self._preview_payload(scroll_into_view=scroll_into_view)

    def find_next_buttons(self) -> dict[str, Any]:
        with self._lock:
            self._ensure_page()
            buttons = self.page.evaluate(NEXT_BUTTON_SCRIPT)
            return {"items": buttons, "selected": self.next_button_selector}

    def set_next_button(self, selector: str) -> dict[str, Any]:
        with self._lock:
            self._ensure_page()
            self.next_button_selector = selector
            return {"selected": self.next_button_selector}

    def click_next(self) -> dict[str, Any]:
        with self._lock:
            self._ensure_page()
            if not self.next_button_selector:
                raise ValueError("Selector tombol berikutnya belum dipilih.")

            previous_url = self.page.url
            self.page.locator(self.next_button_selector).first.click()
            self._wait_ready()
            self.url = self.page.url
            self.title = self.page.title()
            preferred_selector = self._active_selector()
            if self.page.url == previous_url and preferred_selector:
                try:
                    self.page.locator(preferred_selector).first.scroll_into_view_if_needed()
                except Exception:
                    pass
            self._scan_candidates(preferred_selector=preferred_selector)
            return self.preview()

    def scroll_once(self, min_delay: float = 1.0, max_delay: float = 2.0) -> dict[str, Any]:
        with self._lock:
            self._ensure_page()
            delay_min = max(0.0, float(min_delay))
            delay_max = max(delay_min, float(max_delay))
            selector = self._active_selector()
            self.last_scroll_result = self.page.evaluate(SCROLL_SCRIPT, selector)
            if (self.last_scroll_result or {}).get("target") == "window":
                try:
                    self.page.mouse.wheel(0, 700)
                except Exception:
                    pass
            time.sleep(random.uniform(delay_min, delay_max))
            self._wait_ready()
            self.url = self.page.url
            self.title = self.page.title()
            self._scan_candidates(preferred_selector=selector)
            payload = self._preview_payload(scroll_into_view=False)
            payload["scroll"] = {
                "min_delay": delay_min,
                "max_delay": delay_max,
                **(self.last_scroll_result or {}),
            }
            return payload

    def _wait_ready(self) -> None:
        if self.page is None:
            return
        try:
            self.page.wait_for_load_state(
                "networkidle",
                timeout=self.settings.playwright_timeout_ms,
            )
        except PlaywrightTimeoutError:
            pass

    def _ensure_page(self) -> None:
        if self.page is None:
            raise ValueError("Belum ada halaman yang dibuka.")

    def _active_selector(self) -> str:
        if not self.candidates:
            return ""
        if self.active_index >= len(self.candidates):
            self.active_index = 0
        return _clean_value(self.candidates[self.active_index].get("selector"))

    def _scan_candidates(self, preferred_selector: str = "") -> None:
        payload = self.page.evaluate(self._scan_script)
        self.url = _clean_value(payload.get("url")) or self.page.url
        self.title = _clean_value(payload.get("title")) or self.page.title()
        self.candidates = payload.get("candidates", [])
        if not self.candidates:
            self.active_index = 0
            return

        if preferred_selector:
            for index, candidate in enumerate(self.candidates):
                if _clean_value(candidate.get("selector")) == preferred_selector:
                    self.active_index = index
                    break
            else:
                self.active_index = min(self.active_index, len(self.candidates) - 1)
        else:
            self.active_index = min(self.active_index, len(self.candidates) - 1)

    def _preview_payload(self, scroll_into_view: bool = True) -> dict[str, Any]:
        self._ensure_page()
        if self.extraction_mode == "caption":
            return self._instagram_post_caption_preview()
        if self.extraction_mode == "profile":
            return self._instagram_profile_preview()
        if not self.candidates:
            return {
                "url": self.url,
                "title": self.title,
                "candidate_count": 0,
                "active_index": 0,
                "active_candidate": None,
                "columns": [],
                "rows": [],
                "processing_rows": [],
                "raw_rows": [],
                "source_raw_rows": [],
                "message": "Tidak ada area yang mirip tabel/list ditemukan di halaman ini.",
            }

        self.active_index = min(self.active_index, len(self.candidates) - 1)
        active = dict(self.candidates[self.active_index])
        selector = _clean_value(active.get("selector"))
        activation = self.page.evaluate(
            ACTIVATE_SCRIPT,
            {"selector": selector, "scroll_into_view": scroll_into_view},
        )
        extracted = self.page.evaluate(EXTRACT_SCRIPT, selector)
        raw_rows = extracted.get("rows", [])
        normalized_rows = _normalize_rows(raw_rows, mode=self.extraction_mode)
        transformed_rows = _apply_selected_column_transforms(
            normalized_rows,
            selected_columns=(self.current_extraction_profile or {}).get("columns"),
        )
        transform_debug = _build_transform_debug(
            normalized_rows,
            transformed_rows,
            selected_columns=(self.current_extraction_profile or {}).get("columns"),
            max_rows=self.settings.max_preview_rows,
        )
        columns, rows, column_paths = _tabularize_rows(
            transformed_rows,
            max_columns=self.settings.max_columns,
            max_preview_rows=self.settings.max_preview_rows,
            selected_columns=(self.current_extraction_profile or {}).get("columns"),
        )

        active["activation"] = activation
        return {
            "url": self.url,
            "title": self.title,
            "candidate_count": len(self.candidates),
            "active_index": self.active_index,
            "active_candidate": active,
            "columns": columns,
            "column_paths": column_paths,
            "rows": rows,
            "processing_rows": transformed_rows,
            "raw_rows": _limit_rows(transformed_rows, self.settings.max_preview_rows),
            "source_raw_rows": _limit_rows(raw_rows, self.settings.max_preview_rows),
            "extracted_row_count": len(transformed_rows),
            "source_row_count": len(raw_rows),
            "next_button_selector": self.next_button_selector,
            "headless": self.headless,
            "scroll": self.last_scroll_result,
            "extraction_mode": self.extraction_mode,
            "extraction_profile": self.current_extraction_profile,
            "transform_debug": transform_debug,
        }

    def _instagram_profile_preview(self) -> dict[str, Any]:
        self._ensure_page()
        profile_payload = self.page.evaluate(PROFILE_EXTRACT_SCRIPT)
        row = {
            "profile_picture_url": _clean_value((profile_payload or {}).get("profile_picture_url")),
            "post_count": _clean_value((profile_payload or {}).get("post_count")),
            "follower_count": _clean_value((profile_payload or {}).get("follower_count")),
            "following_count": _clean_value((profile_payload or {}).get("following_count")),
            "profile_description": _clean_value((profile_payload or {}).get("profile_description")),
        }
        row = {key: value for key, value in row.items() if value}

        normalized_rows = [row] if row else []
        transformed_rows = _apply_selected_column_transforms(
            normalized_rows,
            selected_columns=(self.current_extraction_profile or {}).get("columns"),
        )
        transform_debug = _build_transform_debug(
            normalized_rows,
            transformed_rows,
            selected_columns=(self.current_extraction_profile or {}).get("columns"),
            max_rows=self.settings.max_preview_rows,
        )
        columns, rows, column_paths = _tabularize_rows(
            transformed_rows,
            max_columns=self.settings.max_columns,
            max_preview_rows=self.settings.max_preview_rows,
            selected_columns=(self.current_extraction_profile or {}).get("columns"),
        )

        active = {
            "selector": _clean_value(
                ((self.current_extraction_profile or {}).get("candidate_selector")) or "main"
            ),
            "row_count": len(transformed_rows),
            "area": 0,
            "score": 0,
            "sample_texts": [row.get("profile_description", "")] if row.get("profile_description") else [],
        }
        return {
            "url": self.url,
            "title": self.title,
            "candidate_count": 1,
            "active_index": 0,
            "active_candidate": active,
            "columns": columns,
            "column_paths": column_paths,
            "rows": rows,
            "processing_rows": transformed_rows,
            "raw_rows": _limit_rows(transformed_rows, self.settings.max_preview_rows),
            "source_raw_rows": _limit_rows(normalized_rows, self.settings.max_preview_rows),
            "extracted_row_count": len(transformed_rows),
            "source_row_count": len(normalized_rows),
            "next_button_selector": self.next_button_selector,
            "headless": self.headless,
            "scroll": self.last_scroll_result,
            "extraction_mode": self.extraction_mode,
            "extraction_profile": self.current_extraction_profile,
            "transform_debug": transform_debug,
        }

    def _build_scan_script(self) -> str:
        return SCAN_SCRIPT_TEMPLATE % self.settings.max_candidates

    def _instagram_post_caption_preview(self) -> dict[str, Any]:
        self._ensure_page()
        caption = ""
        username = ""
        likes = ""
        comments = ""
        reposts = ""
        posted_at = ""
        hashtags = ""
        try:
            og_description = _clean_value(
                self.page.locator("meta[property='og:description']").first.get_attribute("content")
            )
            if og_description:
                parsed = _parse_instagram_post_metadata(og_description)
                username = parsed.get("username", "")
                likes = parsed.get("likes", "")
                comments = parsed.get("comments", "")
                posted_at = parsed.get("posted_at", "")
                hashtags = parsed.get("hashtags", "")
                caption = parsed.get("caption", "")

            time_payload = self.page.evaluate(POST_TIME_EXTRACT_SCRIPT)
            if isinstance(time_payload, dict):
                posted_at = (
                    _clean_value(time_payload.get("datetime"))
                    or _clean_value(time_payload.get("title"))
                    or _clean_value(time_payload.get("text"))
                    or posted_at
                )

            engagement_payload = self.page.evaluate(POST_ENGAGEMENT_EXTRACT_SCRIPT)
            if isinstance(engagement_payload, dict):
                likes = _clean_value(engagement_payload.get("likes")) or likes
                comments = _clean_value(engagement_payload.get("comments")) or comments
                reposts = _clean_value(engagement_payload.get("reposts")) or reposts

            if not caption:
                raw_caption = self.page.evaluate(CAPTION_EXTRACT_SCRIPT)
                caption = _clean_value(raw_caption)
        except Exception:
            caption = ""

        post_url = _clean_value(self.page.url)
        content_type = _detect_instagram_content_type(post_url)
        row = {
            "post_url": post_url,
            "caption": caption,
            "content_type": content_type,
        }
        if username:
            row["username"] = username
        if likes:
            row["likes"] = likes
        if comments:
            row["comments"] = comments
        if reposts:
            row["reposts"] = reposts
        if posted_at:
            row["posted_at"] = posted_at
        if hashtags:
            row["hashtags"] = hashtags

        normalized_rows = [row]
        transformed_rows = _apply_selected_column_transforms(
            normalized_rows,
            selected_columns=(self.current_extraction_profile or {}).get("columns"),
        )
        transform_debug = _build_transform_debug(
            normalized_rows,
            transformed_rows,
            selected_columns=(self.current_extraction_profile or {}).get("columns"),
            max_rows=self.settings.max_preview_rows,
        )
        columns, rows, column_paths = _tabularize_rows(
            transformed_rows,
            max_columns=self.settings.max_columns,
            max_preview_rows=self.settings.max_preview_rows,
            selected_columns=(self.current_extraction_profile or {}).get("columns"),
        )

        active = dict(self.candidates[self.active_index]) if self.candidates else None
        return {
            "url": self.url,
            "title": self.title,
            "candidate_count": len(self.candidates),
            "active_index": self.active_index,
            "active_candidate": active,
            "columns": columns,
            "column_paths": column_paths,
            "rows": rows,
            "processing_rows": transformed_rows,
            "raw_rows": _limit_rows(transformed_rows, self.settings.max_preview_rows),
            "source_raw_rows": [],
            "extracted_row_count": len(transformed_rows),
            "source_row_count": 1,
            "next_button_selector": self.next_button_selector,
            "headless": self.headless,
            "scroll": self.last_scroll_result,
            "extraction_mode": self.extraction_mode,
            "extraction_profile": self.current_extraction_profile,
            "transform_debug": transform_debug,
        }


def _clean_value(value: Any) -> str:
    return str(value or "").strip()


def _limit_rows(rows: list[dict[str, Any]], max_rows: int | None) -> list[dict[str, Any]]:
    if max_rows is None:
        return rows
    return rows[:max(0, max_rows)]


def _column_label(path: str) -> str:
    source, _, suffix = path.partition(" ")
    segments = [segment for segment in source.split("/") if segment]
    leaf = segments[-1] if segments else source
    bits = [bit for bit in leaf.split(".") if bit]
    tag = bits[0] if bits else "value"
    classes = bits[1:]

    preferred = None
    for class_name in reversed(classes):
        normalized = class_name.replace("-", "_")
        if normalized and not normalized.isdigit():
            preferred = normalized
            break

    label = preferred or tag.replace("-", "_") or "value"
    if suffix:
        label = f"{label}_{suffix.strip().replace(' ', '_')}"
    return label


def _tabularize_rows(
    rows: list[dict[str, Any]],
    *,
    max_columns: int,
    max_preview_rows: int | None,
    selected_columns: list[dict[str, str]] | None = None,
) -> tuple[list[str], list[list[str]], list[str]]:
    if not rows:
        return [], [], []

    counts = Counter()
    for row in rows:
        counts.update(row.keys())

    if selected_columns:
        ordered_paths = [
            _clean_value(item.get("source_path"))
            for item in selected_columns
            if _clean_value(item.get("source_path"))
        ][:max_columns]
        columns = [
            _clean_value(item.get("label")) or _column_label(_clean_value(item.get("source_path")))
            for item in selected_columns
            if _clean_value(item.get("source_path"))
        ][:max_columns]
        column_transforms = [
            _resolve_selected_column_transform(item)
            for item in selected_columns
            if _clean_value(item.get("source_path"))
        ][:max_columns]
    else:
        ordered_paths = [
            path for path, _count in sorted(counts.items(), key=lambda item: (-item[1], item[0]))
        ][:max_columns]

        columns = []
        column_transforms = [None] * len(ordered_paths)
        used_names: Counter[str] = Counter()
        for path in ordered_paths:
            base_name = _column_label(path)
            used_names[base_name] += 1
            column_name = (
                base_name if used_names[base_name] == 1 else f"{base_name}_{used_names[base_name]}"
            )
            columns.append(column_name)

    preview_rows = rows if max_preview_rows is None else rows[:max_preview_rows]
    table_rows: list[list[str]] = []
    for row in preview_rows:
        values: list[str] = []
        for index, path in enumerate(ordered_paths):
            value = row.get(path, "")
            transform = column_transforms[index] if index < len(column_transforms) else None
            if transform is not None:
                value = transform(value)
            values.append(_stringify_cell_value(value))
        table_rows.append(values)

    return columns, table_rows, ordered_paths


def _resolve_selected_column_transform(
    selected_column: dict[str, str],
) -> Any:
    label = _clean_value(selected_column.get("label")).lower()
    if label in {"published_at", "commented_at"}:
        return _normalize_datetime_value
    if label in {
        "like_count",
        "comment_count",
        "share_count",
        "repost_count",
        "reply_count",
        "post_count",
        "follower_count",
        "following_count",
    }:
        return _normalize_count_value
    return None


def _apply_selected_column_transforms(
    rows: list[dict[str, Any]],
    *,
    selected_columns: list[dict[str, str]] | None = None,
) -> list[dict[str, Any]]:
    if not rows or not selected_columns:
        return rows

    transforms_by_path: dict[str, Any] = {}
    for item in selected_columns:
        path = _clean_value(item.get("source_path"))
        if not path:
            continue
        transform = _resolve_selected_column_transform(item)
        if transform is not None:
            transforms_by_path[path] = transform

    if not transforms_by_path:
        return rows

    transformed_rows: list[dict[str, Any]] = []
    for row in rows:
        next_row = dict(row)
        for item in selected_columns:
            path = _clean_value(item.get("source_path"))
            if not path:
                continue
            transform = transforms_by_path.get(path)
            if transform is None:
                continue
            if path in next_row or _selected_column_defaults_to_zero(item):
                next_row[path] = transform(next_row.get(path))
        transformed_rows.append(next_row)
    return transformed_rows


def _build_transform_debug(
    source_rows: list[dict[str, Any]],
    transformed_rows: list[dict[str, Any]],
    *,
    selected_columns: list[dict[str, str]] | None = None,
    max_rows: int | None = None,
) -> list[dict[str, Any]]:
    if not selected_columns:
        return []

    debug_columns: list[tuple[str, str]] = []
    for item in selected_columns:
        path = _clean_value(item.get("source_path"))
        label = _clean_value(item.get("label"))
        transform = _resolve_selected_column_transform(item)
        if path and label and transform is not None:
            debug_columns.append((path, label))

    if not debug_columns:
        return []

    source_preview_rows = source_rows if max_rows is None else source_rows[:max_rows]
    transformed_preview_rows = transformed_rows if max_rows is None else transformed_rows[:max_rows]
    items: list[dict[str, Any]] = []
    for index, (source_row, transformed_row) in enumerate(
        zip(source_preview_rows, transformed_preview_rows, strict=False)
    ):
        fields: list[dict[str, str]] = []
        for path, label in debug_columns:
            before = _clean_value(source_row.get(path))
            after = _clean_value(transformed_row.get(path))
            if before or after:
                fields.append(
                    {
                        "source_path": path,
                        "label": label,
                        "before": before,
                        "after": after,
                    }
                )
        if fields:
            items.append({"row_index": index, "fields": fields})
    return items


def _normalize_datetime_value(value: Any) -> str:
    text = _clean_value(value)
    if not text:
        return ""

    parsed = _parse_datetime_value(text)
    if parsed is None:
        return text
    return parsed.strftime("%Y-%m-%d %H:%M:%S")


def _normalize_count_value(value: Any) -> str:
    text = _clean_value(value)
    if not text:
        return "0"

    lowered = text.lower()
    lowered = re.sub(r"\blikes?\b", "", lowered, flags=re.IGNORECASE)
    lowered = re.sub(r"\bcomments?\b", "", lowered, flags=re.IGNORECASE)
    lowered = re.sub(r"\breplies?\b", "", lowered, flags=re.IGNORECASE)
    lowered = re.sub(r"\breposts?\b", "", lowered, flags=re.IGNORECASE)
    lowered = re.sub(r"\bshares?\b", "", lowered, flags=re.IGNORECASE)
    lowered = re.sub(r"\s+", "", lowered)
    if not lowered:
        return "0"

    match = re.fullmatch(r"(?P<number>\d+(?:[.,]\d+)?)(?P<suffix>[kmb])?", lowered)
    if not match:
        digits_only = re.sub(r"[^\d]", "", lowered)
        return digits_only or "0"

    number_text = match.group("number")
    try:
        if "." in number_text and "," in number_text:
            normalized_number_text = number_text.replace(",", "")
            number = float(normalized_number_text)
        elif "," in number_text:
            parts = number_text.split(",")
            if len(parts) > 1 and all(part.isdigit() for part in parts) and len(parts[-1]) == 3:
                number = float("".join(parts))
            else:
                number = float(number_text.replace(",", "."))
        elif "." in number_text:
            parts = number_text.split(".")
            if len(parts) > 1 and all(part.isdigit() for part in parts) and len(parts[-1]) == 3:
                number = float("".join(parts))
            else:
                number = float(number_text)
        else:
            number = float(number_text)
    except ValueError:
        return text

    suffix = match.group("suffix")
    multiplier = 1
    if suffix == "k":
        multiplier = 1_000
    elif suffix == "m":
        multiplier = 1_000_000
    elif suffix == "b":
        multiplier = 1_000_000_000

    normalized = int(number * multiplier)
    return str(normalized)


def _selected_column_defaults_to_zero(selected_column: dict[str, str]) -> bool:
    label = _clean_value(selected_column.get("label")).lower()
    return label in {
        "like_count",
        "comment_count",
        "share_count",
        "repost_count",
        "reply_count",
        "post_count",
        "follower_count",
        "following_count",
    }


def _parse_datetime_value(value: str) -> datetime | None:
    text = _clean_value(value)
    if not text:
        return None

    now = datetime.now().replace(microsecond=0)
    lowered = re.sub(r"\s+", " ", text).strip().lower()
    lowered = re.sub(r"(\d)([a-zA-Z])", r"\1 \2", lowered)
    lowered = re.sub(r"([a-zA-Z])(\d)", r"\1 \2", lowered)
    lowered = lowered.removesuffix(" ago").strip()

    if lowered in {"now", "just now"}:
        return now
    if lowered == "today":
        return now.replace(hour=0, minute=0, second=0)
    if lowered == "yesterday":
        return (now - timedelta(days=1)).replace(hour=0, minute=0, second=0)

    relative_match = re.fullmatch(
        r"(?P<amount>\d+)\s*(?P<unit>"
        r"s|sec|secs|second|seconds|"
        r"m|min|mins|minute|minutes|"
        r"h|hr|hrs|hour|hours|"
        r"d|day|days|"
        r"w|wk|wks|week|weeks|"
        r"mo|mon|mons|month|months|"
        r"y|yr|yrs|year|years"
        r")",
        lowered,
    )
    if relative_match:
        amount = int(relative_match.group("amount"))
        unit = relative_match.group("unit")
        if unit in {"s", "sec", "secs", "second", "seconds"}:
            return now - timedelta(seconds=amount)
        if unit in {"m", "min", "mins", "minute", "minutes"}:
            return now - timedelta(minutes=amount)
        if unit in {"h", "hr", "hrs", "hour", "hours"}:
            return now - timedelta(hours=amount)
        if unit in {"d", "day", "days"}:
            return now - timedelta(days=amount)
        if unit in {"w", "wk", "wks", "week", "weeks"}:
            return now - timedelta(weeks=amount)
        if unit in {"mo", "mon", "mons", "month", "months"}:
            return now - timedelta(days=amount * 30)
        if unit in {"y", "yr", "yrs", "year", "years"}:
            return now - timedelta(days=amount * 365)

    weekday_names = {
        "monday": 0,
        "tuesday": 1,
        "wednesday": 2,
        "thursday": 3,
        "friday": 4,
        "saturday": 5,
        "sunday": 6,
    }
    if lowered in weekday_names:
        target_weekday = weekday_names[lowered]
        days_back = (now.weekday() - target_weekday) % 7
        if days_back == 0:
            days_back = 7
        return (now - timedelta(days=days_back)).replace(hour=0, minute=0, second=0)

    compact = text.replace("T", " ").replace("Z", "").strip()
    compact = re.sub(r"\s+", " ", compact)
    normalized = re.sub(r"\s+at\s+", " ", compact, flags=re.IGNORECASE)
    normalized = re.sub(r"(?<=\d)(st|nd|rd|th)\b", "", normalized, flags=re.IGNORECASE)
    normalized = re.sub(r"\s+(am|pm)\b", lambda m: f" {m.group(1).upper()}", normalized)

    iso_candidate = normalized.replace("Z", "+00:00")
    try:
        parsed_iso = datetime.fromisoformat(iso_candidate)
        if parsed_iso.tzinfo is not None:
            return parsed_iso.astimezone(JAKARTA_TIMEZONE).replace(tzinfo=None)
        return parsed_iso
    except ValueError:
        pass

    formats = [
        "%Y-%m-%d %H:%M:%S",
        "%Y-%m-%d %H:%M",
        "%Y-%m-%d",
        "%Y/%m/%d %H:%M:%S",
        "%Y/%m/%d %H:%M",
        "%Y/%m/%d",
        "%d-%m-%Y %H:%M:%S",
        "%d-%m-%Y %H:%M",
        "%d-%m-%Y",
        "%d/%m/%Y %H:%M:%S",
        "%d/%m/%Y %H:%M",
        "%d/%m/%Y",
        "%B %d, %Y %H:%M:%S",
        "%B %d, %Y %H:%M",
        "%B %d, %Y",
        "%b %d, %Y %H:%M:%S",
        "%b %d, %Y %H:%M",
        "%b %d, %Y",
        "%d %B %Y %H:%M:%S",
        "%d %B %Y %H:%M",
        "%d %B %Y",
        "%d %b %Y %H:%M:%S",
        "%d %b %Y %H:%M",
        "%d %b %Y",
        "%B %d %Y %H:%M:%S",
        "%B %d %Y %H:%M",
        "%B %d %Y",
        "%b %d %Y %H:%M:%S",
        "%b %d %Y %H:%M",
        "%b %d %Y",
        "%B %d, %H:%M:%S",
        "%B %d, %H:%M",
        "%B %d",
        "%b %d, %H:%M:%S",
        "%b %d, %H:%M",
        "%b %d",
        "%d %B %H:%M:%S",
        "%d %B %H:%M",
        "%d %B",
        "%d %b %H:%M:%S",
        "%d %b %H:%M",
        "%d %b",
        "%m/%d/%Y %H:%M:%S",
        "%m/%d/%Y %H:%M",
        "%m/%d/%Y",
        "%Y-%m-%d %I:%M:%S %p",
        "%Y-%m-%d %I:%M %p",
        "%B %d, %Y %I:%M:%S %p",
        "%B %d, %Y %I:%M %p",
        "%b %d, %Y %I:%M:%S %p",
        "%b %d, %Y %I:%M %p",
        "%d %B %Y %I:%M:%S %p",
        "%d %B %Y %I:%M %p",
        "%d %b %Y %I:%M:%S %p",
        "%d %b %Y %I:%M %p",
        "%B %d %Y %I:%M:%S %p",
        "%B %d %Y %I:%M %p",
        "%b %d %Y %I:%M:%S %p",
        "%b %d %Y %I:%M %p",
        "%B %d, %I:%M:%S %p",
        "%B %d, %I:%M %p",
        "%b %d, %I:%M:%S %p",
        "%b %d, %I:%M %p",
        "%d %B %I:%M:%S %p",
        "%d %B %I:%M %p",
        "%d %b %I:%M:%S %p",
        "%d %b %I:%M %p",
    ]
    for fmt in formats:
        try:
            parsed = datetime.strptime(normalized, fmt)
            if "%Y" not in fmt:
                parsed = parsed.replace(year=now.year)
            if "%H" not in fmt and "%I" not in fmt:
                parsed = parsed.replace(hour=0, minute=0, second=0)
            elif "%S" not in fmt:
                parsed = parsed.replace(second=0)
            return parsed
        except ValueError:
            continue

    return None


def _validate_extraction_mode(value: str) -> ExtractionMode:
    normalized = str(value or "comment").strip().lower()
    aliases = {
        "generic": "comment",
        "comment": "comment",
        "instagram_post_comments": "comment",
        "instagram_profile_posts": "post",
        "post": "post",
        "instagram_post_captions": "caption",
        "caption": "caption",
        "instagram_profile_description": "profile",
        "profile": "profile",
    }
    resolved = aliases.get(normalized)
    if resolved is None:
        raise ValueError(f"Unsupported extraction mode: {value}")
    return resolved  # type: ignore[return-value]


def _normalize_rows(
    rows: list[dict[str, str]],
    *,
    mode: ExtractionMode,
) -> list[dict[str, str]]:
    if mode == "post":
        return _normalize_instagram_profile_posts(rows)
    return rows


def _normalize_instagram_profile_posts(rows: list[dict[str, str]]) -> list[dict[str, str]]:
    items: list[dict[str, str]] = []
    seen_urls: set[str] = set()

    for row in rows:
        grouped: dict[str, dict[str, str]] = {}
        for path, value in row.items():
            base_path, suffix = _split_numeric_suffix(path)
            bucket = grouped.setdefault(suffix, {})
            bucket[base_path] = value

        for suffix in sorted(grouped.keys(), key=_suffix_sort_key):
            normalized = _normalize_instagram_profile_post_item(grouped[suffix])
            post_url = normalized.get("post_url", "")
            if not post_url or post_url in seen_urls:
                continue
            seen_urls.add(post_url)
            items.append(normalized)

    return items


def _split_numeric_suffix(path: str) -> tuple[str, str]:
    head, sep, tail = path.rpartition(" ")
    if sep and tail.isdigit():
        return head, tail
    return path, "1"


def _suffix_sort_key(value: str) -> tuple[int, str]:
    return (int(value), value) if value.isdigit() else (1_000_000, value)


def _normalize_instagram_profile_post_item(row: dict[str, str]) -> dict[str, str]:
    post_url = ""
    media_url = ""
    media_type = ""
    row_type = ""
    username = ""

    for path, value in row.items():
        lower_path = path.lower()
        if lower_path.endswith(" href") and not post_url:
            post_url = value
            if "/reel/" in value:
                row_type = "reel"
            elif "/p/" in value:
                row_type = "post"
        elif lower_path.endswith(" src") and not media_url:
            media_url = value
        elif lower_path.endswith("/title") or lower_path.endswith(" title"):
            media_type = value.lower()
        elif not username and "/span" in lower_path and value.startswith("@"):
            username = value.lstrip("@")

    if not media_type:
        media_type = row_type or "unknown"

    normalized: dict[str, str] = {
        "post_url": post_url,
        "media_url": media_url,
        "media_type": media_type,
    }
    if row_type:
        normalized["content_type"] = row_type
    if username:
        normalized["username"] = username
    return normalized


def _parse_instagram_caption_text(value: str, username: str = "") -> str:
    text = _clean_value(value)
    if not text:
        return ""

    text = re.sub(
        r"^[\d.,]+\s*[KMB]?\s+likes?,\s*[\d.,]+\s*[KMB]?\s+comments?\s*-\s*",
        "",
        text,
        flags=re.IGNORECASE,
    )
    if username:
        escaped_username = re.escape(username.lstrip("@"))
        text = re.sub(
            rf"^{escaped_username}\s+on\s+[^:]+:\s*",
            "",
            text,
            flags=re.IGNORECASE,
        )
    elif ": " in text:
        text = text.split(": ", 1)[1]

    text = text.strip()
    if text.startswith('"') and text.endswith('".'):
        text = text[1:-2].strip()
    elif text.startswith('"') and text.endswith('"'):
        text = text[1:-1].strip()

    return text.strip()


def _parse_instagram_caption_username(value: str) -> str:
    text = _clean_value(value)
    if not text:
        return ""
    match = re.search(r"-\s*([A-Za-z0-9._]+)\s+on\s+", text)
    if not match:
        return ""
    return _clean_value(match.group(1)).lstrip("@")


def _parse_instagram_post_metadata(value: str) -> dict[str, Any]:
    text = _clean_value(value)
    if not text:
        return {
            "username": "",
            "likes": "",
            "comments": "",
            "posted_at": "",
            "hashtags": "",
            "caption": "",
        }

    username = _parse_instagram_caption_username(text)
    likes = ""
    comments = ""
    posted_at = ""

    engagement_match = re.search(
        r"^(?P<likes>[\d.,]+\s*[KMB]?)\s+likes?,\s*(?P<comments>[\d.,]+\s*[KMB]?)\s+comments?\s*-\s*",
        text,
        flags=re.IGNORECASE,
    )
    if engagement_match:
        likes = _clean_value(engagement_match.group("likes"))
        comments = _clean_value(engagement_match.group("comments"))

    date_match = re.search(
        r"\bon\s+(?P<posted_at>[^:]+):\s*",
        text,
        flags=re.IGNORECASE,
    )
    if date_match:
        posted_at = _clean_value(date_match.group("posted_at"))

    caption = _parse_instagram_caption_text(text, username)
    hashtags_list = list(dict.fromkeys(re.findall(r"#[^\s#]+", caption)))
    hashtags = " ".join(hashtags_list)

    return {
        "username": username,
        "likes": likes,
        "comments": comments,
        "posted_at": posted_at,
        "hashtags": hashtags,
        "hashtags_list": hashtags_list,
        "caption": caption,
    }


def _stringify_cell_value(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, list):
        return ", ".join(_clean_value(item) for item in value if _clean_value(item))
    return str(value)


def _detect_instagram_content_type(post_url: str) -> str:
    if "/reel/" in post_url:
        return "reel"
    if "/p/" in post_url:
        return "post"
    return "unknown"


PROFILE_EXTRACT_SCRIPT = r"""
() => {
  const clean = (value) => (value || "").replace(/\\u00a0/g, " ").replace(/\\s+/g, " ").trim();
  const normalizeUrl = (value) => clean(value).replace(/&amp;/g, "&");
  const textWithBreaks = (element) => {
    if (!element) {
      return "";
    }
    const clone = element.cloneNode(true);
    clone.querySelectorAll("span, div").forEach((node) => {
      const text = clean(node.textContent).toLowerCase();
      if (text === "more" || text === "... more" || text === "...more") {
        node.remove();
      }
    });
    clone.querySelectorAll("br").forEach((node) => node.replaceWith("\\n"));
    return (clone.textContent || "")
      .replace(/\\u00a0/g, " ")
      .replace(/\.{3}\s*more$/i, "")
      .replace(/\\n\\s+/g, "\\n")
      .replace(/\\s+\\n/g, "\\n")
      .replace(/\\n{3,}/g, "\\n\\n")
      .trim();
  };

  const isIgnoredBioText = (text) => {
    const lowered = clean(text).toLowerCase();
    return (
      !lowered ||
      lowered === "more" ||
      lowered === "... more" ||
      lowered === "...more" ||
      lowered === "media" ||
      lowered.includes("verified") ||
      lowered.includes("options") ||
      lowered.includes("followers") ||
      lowered.includes("following") ||
      lowered.includes("posts")
    );
  };

  const countRegexByLabel = {
    posts: /([\\d.,]+(?:\\s*[KMB])?)\\s+posts?/i,
    followers: /([\\d.,]+(?:\\s*[KMB])?)\\s+followers?/i,
    following: /([\\d.,]+(?:\\s*[KMB])?)\\s+following/i,
  };

  function findStatsContainer() {
    const containers = Array.from(document.querySelectorAll("div"));
    for (const container of containers) {
      const text = clean(container.textContent);
      if (!text) {
        continue;
      }
      const lowered = text.toLowerCase();
      if (
        lowered.includes("posts") &&
        lowered.includes("followers") &&
        lowered.includes("following")
      ) {
        const directChildren = Array.from(container.children || []);
        if (directChildren.length >= 3) {
          const firstThree = directChildren.slice(0, 3).map((child) => clean(child.textContent).toLowerCase());
          const looksLikeStatsRow =
            firstThree.length === 3 &&
            firstThree[0].includes("posts") &&
            firstThree[1].includes("followers") &&
            firstThree[2].includes("following");
          if (looksLikeStatsRow) {
            return container;
          }
        }

        const nestedCandidates = directChildren.filter((child) => child instanceof Element);
        for (const child of nestedCandidates) {
          const nestedChildren = Array.from(child.children || []);
          if (nestedChildren.length < 3) {
            continue;
          }
          const firstThree = nestedChildren.slice(0, 3).map((item) => clean(item.textContent).toLowerCase());
          const looksLikeStatsRow =
            firstThree.length === 3 &&
            firstThree[0].includes("posts") &&
            firstThree[1].includes("followers") &&
            firstThree[2].includes("following");
          if (looksLikeStatsRow) {
            return child;
          }
        }
      }
    }
    return null;
  }

  function extractCountFromStatItem(item, label) {
    if (!item) {
      return "";
    }
    const text = clean(item.textContent);
    if (!text) {
      return "";
    }

    if (label === "followers") {
      const titledNode = item.querySelector("[title]");
      const titled = clean(titledNode && (titledNode.getAttribute("title") || titledNode.textContent));
      if (titled) {
        return titled;
      }
    }

    const match = text.match(countRegexByLabel[label]);
    if (match) {
      return clean(match[1]);
    }

    const nestedSpanTexts = Array.from(item.querySelectorAll("span"))
      .map((node) => clean(node.textContent))
      .filter(Boolean);
    for (const candidate of nestedSpanTexts) {
      if (/^[\d.,]+(?:\s*[KMB])?$/i.test(candidate)) {
        return candidate;
      }
    }

    return "";
  }

  function findProfilePictureUrl() {
    const currentPath = clean(window.location.pathname).replace(/\/+$/, "") || "/";
    const currentSlug = currentPath.split("/").filter(Boolean)[0] || "";
    const normalizedCurrentHref = currentSlug ? `/${currentSlug}/` : "";
    const candidates = Array.from(document.querySelectorAll("img[alt*='profile picture']"));
    const prioritized = candidates.sort((left, right) => {
      const leftAlt = clean(left.getAttribute("alt")).toLowerCase();
      const rightAlt = clean(right.getAttribute("alt")).toLowerCase();
      const leftHref = clean(left.closest("a")?.getAttribute("href"));
      const rightHref = clean(right.closest("a")?.getAttribute("href"));

      const leftMatchesCurrentProfile =
        (currentSlug && leftAlt.startsWith(`${currentSlug.toLowerCase()}'s profile picture`)) ||
        (normalizedCurrentHref && leftHref === normalizedCurrentHref)
          ? 1
          : 0;
      const rightMatchesCurrentProfile =
        (currentSlug && rightAlt.startsWith(`${currentSlug.toLowerCase()}'s profile picture`)) ||
        (normalizedCurrentHref && rightHref === normalizedCurrentHref)
          ? 1
          : 0;
      if (leftMatchesCurrentProfile !== rightMatchesCurrentProfile) {
        return rightMatchesCurrentProfile - leftMatchesCurrentProfile;
      }

      const leftInTopSection = left.closest("section.xlo4toe") ? 1 : 0;
      const rightInTopSection = right.closest("section.xlo4toe") ? 1 : 0;
      if (leftInTopSection !== rightInTopSection) {
        return rightInTopSection - leftInTopSection;
      }

      const leftHasProfileLink = left.closest("a[href^='/']") ? 1 : 0;
      const rightHasProfileLink = right.closest("a[href^='/']") ? 1 : 0;
      if (leftHasProfileLink !== rightHasProfileLink) {
        return rightHasProfileLink - leftHasProfileLink;
      }

      const leftWidth = Number(left.getAttribute("width")) || left.clientWidth || 0;
      const rightWidth = Number(right.getAttribute("width")) || right.clientWidth || 0;
      return rightWidth - leftWidth;
    });

    for (const node of prioritized) {
      const src = normalizeUrl(
        node.getAttribute("src") ||
        node.getAttribute("data-src") ||
        node.currentSrc
      );
      if (src) {
        return src;
      }
    }
    return "";
  }

  function findCount(label) {
    const statsContainer = findStatsContainer();
    if (statsContainer) {
      const items = Array.from(statsContainer.children || []);
      const itemIndexByLabel = {
        posts: 0,
        followers: 1,
        following: 2,
      };
      const positionalItem = items[itemIndexByLabel[label]];
      const positionalValue = extractCountFromStatItem(positionalItem, label);
      if (positionalValue) {
        return positionalValue;
      }

      for (const item of items) {
        const text = clean(item.textContent);
        if (!text) {
          continue;
        }
        const lowered = text.toLowerCase();
        if (!lowered.includes(label)) {
          continue;
        }
        const matchedValue = extractCountFromStatItem(item, label);
        if (matchedValue) {
          return matchedValue;
        }
      }
    }

    const pattern = countRegexByLabel[label];
    const elements = Array.from(document.querySelectorAll("a, span, div, li"));
    for (const element of elements) {
      const text = clean(element.textContent);
      if (!text) {
        continue;
      }
      const match = text.match(pattern);
      if (!match) {
        continue;
      }
      const titleNode = element.querySelector("[title]");
      const titled = clean(titleNode && (titleNode.getAttribute("title") || titleNode.textContent));
      if (titled) {
        return titled;
      }
      return clean(match[1]);
    }

    const meta = document.querySelector("meta[property='og:description']");
    const metaContent = clean(meta && meta.getAttribute("content"));
    const metaMatch = metaContent.match(pattern);
    return metaMatch ? clean(metaMatch[1]) : "";
  }

  function findDescription() {
    const profileInfoBlocks = Array.from(document.querySelectorAll("div.x7a106z"));
    for (const block of profileInfoBlocks) {
      const buttonSpans = Array.from(block.querySelectorAll("span > div[role='button'] > span"));
      const blockCandidates = [];
      for (const node of buttonSpans) {
        const text = textWithBreaks(node);
        if (!text) {
          continue;
        }
        if (node.closest("a[href*='threads.com']")) {
          continue;
        }
        if (isIgnoredBioText(text)) {
          continue;
        }
        blockCandidates.push(text);
      }
      if (blockCandidates.length) {
        blockCandidates.sort((left, right) => right.length - left.length);
        return blockCandidates[0];
      }
    }

    const directBioSpans = Array.from(
      document.querySelectorAll("span > div[role='button'] > span")
    );
    for (const node of directBioSpans) {
      const text = textWithBreaks(node);
      if (!text) {
        continue;
      }
      if (node.closest("a[href*='threads.com']")) {
        continue;
      }
      if (isIgnoredBioText(text)) {
        continue;
      }
      if (text.includes("\n") || /[#@]/.test(text) || text.length >= 24) {
        return text;
      }
    }

    const mediaLabels = Array.from(document.querySelectorAll("div, span"))
      .filter((element) => clean(element.textContent) === "Media");

    for (const label of mediaLabels) {
      const sectionRoot =
        label.closest("section") ||
        label.closest("div.x7a106z") ||
        label.parentElement?.parentElement?.parentElement;
      if (!sectionRoot) {
        continue;
      }

      const bioCandidates = Array.from(sectionRoot.querySelectorAll("span"))
        .filter((element) => {
          if (element.closest("a[href*='threads.com']")) {
            return false;
          }
          if (!element.querySelector("br")) {
            return false;
          }
          const text = textWithBreaks(element);
          const lowered = text.toLowerCase();
          if (!text) {
            return false;
          }
          if (lowered === "media") {
            return false;
          }
          if (lowered.includes(" followers") || lowered.includes(" following") || lowered.includes(" posts")) {
            return false;
          }
          return true;
        })
        .map((element) => textWithBreaks(element))
        .filter(Boolean);

      if (bioCandidates.length) {
        return bioCandidates[0];
      }
    }

    const main = document.querySelector("main") || document.body;
    const fallbackCandidates = Array.from(main.querySelectorAll("span, div, p"))
      .filter((element) => !element.closest("a[href*='threads.com']"))
      .map((element) => textWithBreaks(element))
      .filter(Boolean)
      .filter((text) => {
        const lowered = text.toLowerCase();
        if (lowered.includes(" followers") || lowered.includes(" following") || lowered.includes(" posts")) {
          return false;
        }
        if (lowered === "media" || lowered.includes("threads")) {
          return false;
        }
        if (text.length < 12) {
          return false;
        }
        return text.includes("\\n") || /[#@]/.test(text) || text.length >= 32;
      })
      .sort((left, right) => right.length - left.length);

    if (fallbackCandidates.length) {
      return fallbackCandidates[0];
    }

    const meta = document.querySelector("meta[property='og:description']");
    return clean(meta && meta.getAttribute("content"));
  }

  return {
    profile_picture_url: findProfilePictureUrl(),
    post_count: findCount("posts"),
    follower_count: findCount("followers"),
    following_count: findCount("following"),
    profile_description: findDescription(),
  };
}
"""


CAPTION_EXTRACT_SCRIPT = """
() => {
  const clean = (value) => (value || "").replace(/\\s+/g, " ").trim();
  const selectors = [
    "article h1",
    "article ul h1",
    "main h1",
  ];

  for (const selector of selectors) {
    const node = document.querySelector(selector);
    const text = clean(node && node.textContent);
    if (text) {
      return text;
    }
  }

  return "";
}
"""


POST_TIME_EXTRACT_SCRIPT = """
() => {
  const clean = (value) => (value || "").replace(/\\s+/g, " ").trim();
  const selectors = [
    "time[datetime]",
    "article time[datetime]",
    "main time[datetime]",
  ];

  for (const selector of selectors) {
    const node = document.querySelector(selector);
    if (!node) {
      continue;
    }
    return {
      datetime: clean(node.getAttribute("datetime")),
      title: clean(node.getAttribute("title")),
      text: clean(node.textContent),
    };
  }

  return {
    datetime: "",
    title: "",
    text: "",
  };
}
"""


POST_ENGAGEMENT_EXTRACT_SCRIPT = """
() => {
  const clean = (value) => (value || "").replace(/\\s+/g, " ").trim();
  const countPattern = /(\\d+(?:[.,]\\d+)?\\s*[KMB]?)/i;

  function extractCountNearIcon(label) {
    const titleNodes = Array.from(document.querySelectorAll("svg title"));
    const target = titleNodes.find((node) => clean(node.textContent).toLowerCase() === label);
    if (!target) {
      return "";
    }

    const svg = target.closest("svg");
    const seeds = [
      svg,
      svg && svg.parentElement,
      svg && svg.closest("button"),
      svg && svg.closest("a"),
      svg && svg.closest("div"),
    ].filter(Boolean);

    const visited = new Set();
    const containers = [];
    for (const seed of seeds) {
      let current = seed;
      for (let depth = 0; current && depth < 4; depth += 1) {
        if (!visited.has(current)) {
          visited.add(current);
          containers.push(current);
        }
        current = current.parentElement;
      }
    }

    for (const container of containers) {
      const candidates = [
        container,
        container.nextElementSibling,
        container.previousElementSibling,
        container.parentElement && container.parentElement.nextElementSibling,
        container.parentElement,
      ].filter(Boolean);

      for (const candidate of candidates) {
        const texts = [
          clean(candidate.textContent),
          ...Array.from(candidate.querySelectorAll("span, div, a"))
            .map((node) => clean(node.textContent))
            .filter(Boolean),
        ];
        for (const text of texts) {
          if (!text || text.toLowerCase() === label) {
            continue;
          }
          const match = text.match(countPattern);
          if (match) {
            return clean(match[1]);
          }
        }
      }
    }

    return "";
  }

  return {
    likes: extractCountNearIcon("like"),
    comments: extractCountNearIcon("comment"),
    reposts: extractCountNearIcon("repost"),
  };
}
"""


SCAN_SCRIPT_TEMPLATE = """
(() => {
  const EXCLUDED = new Set(["script", "style", "meta", "img", "svg", "noscript"]);

  function cleanText(value) {
    return (value || "").replace(/\\s+/g, " ").trim();
  }

  function validRowElement(element) {
    if (!element || !(element instanceof Element)) {
      return false;
    }
    if (EXCLUDED.has(element.tagName.toLowerCase())) {
      return false;
    }
    return cleanText(element.innerText || element.textContent).length > 0;
  }

  function classNames(element) {
    const raw = typeof element.className === "string"
      ? element.className
      : (element.getAttribute && element.getAttribute("class")) || "";
    return raw
      .split(/\\s+/)
      .map((item) => item.trim())
      .filter(Boolean)
      .filter((item, index, all) => all.indexOf(item) === index);
  }

  function nthSelector(element) {
    const parts = [];
    let current = element;
    while (current && current.tagName && current.tagName.toLowerCase() !== "html") {
      const tagName = current.tagName.toLowerCase();
      let index = 1;
      let sibling = current;
      while ((sibling = sibling.previousElementSibling)) {
        if (sibling.tagName === current.tagName) {
          index += 1;
        }
      }
      parts.unshift(`${tagName}:nth-of-type(${index})`);
      current = current.parentElement;
      if (current && current.tagName && current.tagName.toLowerCase() === "body") {
        parts.unshift("body");
        break;
      }
    }
    return parts.join(" > ");
  }

  function rowAnalysis(container) {
    const children = Array.from(container.children).filter(validRowElement);
    const comboCounts = new Map();

    for (const child of children) {
      const combo = classNames(child).sort().join(" ");
      comboCounts.set(combo, (comboCounts.get(combo) || 0) + 1);
    }

    const threshold = Math.max(2, Math.floor(children.length / 2));
    const commonCombos = Array.from(comboCounts.entries())
      .filter(([combo, count]) => combo && count >= threshold)
      .sort((left, right) => right[1] - left[1])
      .map(([combo]) => combo);

    let rows = children;
    if (commonCombos.length) {
      rows = children.filter((child) => {
        const childCombo = classNames(child).sort().join(" ");
        return commonCombos.includes(childCombo);
      });
    }

    rows = rows.filter((row) => {
      const text = cleanText(row.innerText || row.textContent);
      return text.length > 0;
    });

    return {
      rows,
      rowSelector: rows.length ? nthSelector(rows[0]) : "",
    };
  }

  function collectCandidates() {
    const bodyArea = Math.max(window.innerWidth * window.innerHeight, 1);
    const all = [];
    const seen = new Set();

    for (const element of Array.from(document.body.querySelectorAll("*"))) {
      if (!(element instanceof Element)) {
        continue;
      }

      const rect = element.getBoundingClientRect();
      const area = Math.max(rect.width * rect.height, 0);
      if (!area || area < bodyArea * 0.02) {
        continue;
      }

      const analysis = rowAnalysis(element);
      const rowCount = analysis.rows.length;
      if (rowCount < 3) {
        continue;
      }

      const selector = nthSelector(element);
      if (!selector || seen.has(selector)) {
        continue;
      }
      seen.add(selector);

      const sampleTexts = analysis.rows
        .slice(0, 3)
        .map((row) => cleanText(row.innerText || row.textContent))
        .filter(Boolean)
        .map((text) => text.slice(0, 120));

      const score = Math.round(area * rowCount * rowCount);
      all.push({
        selector,
        row_selector: analysis.rowSelector,
        row_count: rowCount,
        area: Math.round(area),
        score,
        sample_texts: sampleTexts,
      });
    }

    return all.sort((left, right) => right.score - left.score).slice(0, %d);
  }

  function ensureStyle() {
    if (document.getElementById("pw-kawaldata-style")) {
      return;
    }
    const style = document.createElement("style");
    style.id = "pw-kawaldata-style";
    style.textContent = `
      .pw-kawaldata-active-table {
        outline: 3px solid #10b981 !important;
        outline-offset: 2px !important;
      }
      .pw-kawaldata-active-row {
        background: rgba(16, 185, 129, 0.12) !important;
      }
    `;
    document.head.appendChild(style);
  }

  function activate(selector) {
    ensureStyle();
    document.querySelectorAll(".pw-kawaldata-active-table").forEach((node) => {
      node.classList.remove("pw-kawaldata-active-table");
    });
    document.querySelectorAll(".pw-kawaldata-active-row").forEach((node) => {
      node.classList.remove("pw-kawaldata-active-row");
    });

    if (!selector) {
      return { activated: false };
    }

    const container = document.querySelector(selector);
    if (!container) {
      return { activated: false };
    }

    const analysis = rowAnalysis(container);
    container.classList.add("pw-kawaldata-active-table");
    analysis.rows.forEach((row) => row.classList.add("pw-kawaldata-active-row"));
    container.scrollIntoView({ block: "center", inline: "nearest" });

    return {
      activated: true,
      row_count: analysis.rows.length,
      row_selector: analysis.rowSelector,
    };
  }

  return {
    title: document.title || "",
    url: location.href,
    candidates: collectCandidates(),
  };
})()
"""

EXTRACT_SCRIPT = """
(selector) => {
  const EXCLUDED = new Set(["script", "style", "meta", "img", "svg", "noscript"]);

  function cleanText(value) {
    return (value || "").replace(/\\s+/g, " ").trim();
  }

  function shouldIgnoreText(value) {
    const text = cleanText(value);
    if (!text) {
      return true;
    }

    const normalized = text
      .toLowerCase()
      .replace(/[·•]/g, " ")
      .replace(/\\s+/g, " ")
      .trim();

    if (normalized === "edited") {
      return true;
    }
    if (normalized === "reply") {
      return true;
    }
    if (normalized === "like") {
      return true;
    }
    if (normalized === "verified") {
      return true;
    }
    if (normalized === "see translation") {
      return true;
    }
    if (/^view all \\d+ repl(?:y|ies)$/i.test(normalized)) {
      return true;
    }

    return false;
  }

  function ownText(element) {
    const text = Array.from(element.childNodes)
      .filter((node) => node.nodeType === Node.TEXT_NODE)
      .map((node) => node.textContent || "")
      .join(" ");
    return cleanText(text);
  }

  function classNames(element) {
    const raw = typeof element.className === "string"
      ? element.className
      : (element.getAttribute && element.getAttribute("class")) || "";
    return raw
      .split(/\\s+/)
      .map((item) => item.trim())
      .filter(Boolean)
      .filter((item, index, all) => all.indexOf(item) === index)
      .slice(0, 3);
  }

  function validRowElement(element) {
    if (!element || !(element instanceof Element)) {
      return false;
    }
    if (EXCLUDED.has(element.tagName.toLowerCase())) {
      return false;
    }
    return cleanText(element.innerText || element.textContent).length > 0;
  }

  function rowAnalysis(container) {
    const children = Array.from(container.children).filter(validRowElement);
    const comboCounts = new Map();

    for (const child of children) {
      const combo = classNames(child).sort().join(" ");
      comboCounts.set(combo, (comboCounts.get(combo) || 0) + 1);
    }

    const threshold = Math.max(2, Math.floor(children.length / 2));
    const commonCombos = Array.from(comboCounts.entries())
      .filter(([combo, count]) => combo && count >= threshold)
      .sort((left, right) => right[1] - left[1])
      .map(([combo]) => combo);

    let rows = children;
    if (commonCombos.length) {
      rows = children.filter((child) => {
        const childCombo = classNames(child).sort().join(" ");
        return commonCombos.includes(childCombo);
      });
    }

    return rows.filter(validRowElement);
  }

  function pushValue(target, baseKey, value) {
    const text = cleanText(value);
    if (!text) {
      return;
    }
    if (shouldIgnoreText(text)) {
      return;
    }
    let nextKey = baseKey;
    let index = 2;
    while (Object.prototype.hasOwnProperty.call(target, nextKey)) {
      nextKey = `${baseKey} ${index}`;
      index += 1;
    }
    target[nextKey] = text;
  }

  function pushSpecialValue(target, baseKey, value) {
    const text = cleanText(value);
    if (!text) {
      return;
    }
    let nextKey = baseKey;
    let index = 2;
    while (Object.prototype.hasOwnProperty.call(target, nextKey)) {
      nextKey = `${baseKey} ${index}`;
      index += 1;
    }
    target[nextKey] = text;
  }

  function extractReplySummary(node) {
    if (!(node instanceof Element)) {
      return "";
    }

    const candidates = [
      cleanText(node.innerText || node.textContent),
      ...Array.from(node.querySelectorAll("*"))
        .map((child) => cleanText(child.innerText || child.textContent))
        .filter(Boolean),
    ];

    for (const text of candidates) {
      if (/^view all \d+ repl(?:y|ies)$/i.test(text)) {
        return text;
      }
    }

    return "";
  }

  function walk(node, path, target) {
    if (!(node instanceof Element)) {
      return;
    }

    const segmentClasses = classNames(node).map((item) => `.${item}`).join("");
    const segment = `${node.tagName.toLowerCase()}${segmentClasses}`;
    const nextPath = path ? `${path}/${segment}` : `/${segment}`;

    const text = ownText(node);
    if (text) {
      pushValue(target, nextPath, text);
    }

    const href = node.getAttribute("href");
    if (href) {
      pushValue(target, `${nextPath} href`, href);
    }

    const src = node.getAttribute("src");
    if (src) {
      pushValue(target, `${nextPath} src`, src);
    }

    Array.from(node.children).forEach((child) => walk(child, nextPath, target));
  }

  const container = document.querySelector(selector);
  if (!container) {
    return { rows: [], error: "candidate_not_found" };
  }

  const rowElements = rowAnalysis(container);
  const rows = [];
  const rowItems = new Map();

  for (const row of rowElements) {
    const item = {};
    walk(row, "", item);
    if (Object.keys(item).length > 0) {
      rows.push(item);
      rowItems.set(row, item);
    }
  }

  function isReplySummaryText(value) {
    return /^view all \d+ repl(?:y|ies)$/i.test(cleanText(value));
  }

  const replySummaryNodes = Array.from(container.querySelectorAll("*")).filter((node) => {
    if (!isReplySummaryText(node.innerText || node.textContent)) {
      return false;
    }
    return !Array.from(node.children).some((child) =>
      isReplySummaryText(child.innerText || child.textContent)
    );
  });

  for (const summaryNode of replySummaryNodes) {
    let matchedRow = null;
    for (const row of rowElements) {
      if (!rowItems.has(row)) {
        continue;
      }
      const relation = row.compareDocumentPosition(summaryNode);
      if (relation & Node.DOCUMENT_POSITION_FOLLOWING) {
        matchedRow = row;
      }
    }

    if (!matchedRow) {
      continue;
    }

    const replySummary = extractReplySummary(summaryNode);
    if (replySummary) {
      const targetItem = rowItems.get(matchedRow);
      if (targetItem && !Object.prototype.hasOwnProperty.call(targetItem, "/special/view_all_replies")) {
        pushSpecialValue(targetItem, "/special/view_all_replies", replySummary);
      }
    }
  }

  return { rows };
}
"""

ACTIVATE_SCRIPT = """
(payload) => {
  const selector = payload && payload.selector ? payload.selector : "";
  const shouldScrollIntoView = Boolean(payload && payload.scroll_into_view);
  const EXCLUDED = new Set(["script", "style", "meta", "img", "svg", "noscript"]);

  function cleanText(value) {
    return (value || "").replace(/\\s+/g, " ").trim();
  }

  function classNames(element) {
    const raw = typeof element.className === "string"
      ? element.className
      : (element.getAttribute && element.getAttribute("class")) || "";
    return raw
      .split(/\\s+/)
      .map((item) => item.trim())
      .filter(Boolean)
      .filter((item, index, all) => all.indexOf(item) === index);
  }

  function validRowElement(element) {
    if (!element || !(element instanceof Element)) {
      return false;
    }
    if (EXCLUDED.has(element.tagName.toLowerCase())) {
      return false;
    }
    return cleanText(element.innerText || element.textContent).length > 0;
  }

  function rowAnalysis(container) {
    const children = Array.from(container.children).filter(validRowElement);
    const comboCounts = new Map();

    for (const child of children) {
      const combo = classNames(child).sort().join(" ");
      comboCounts.set(combo, (comboCounts.get(combo) || 0) + 1);
    }

    const threshold = Math.max(2, Math.floor(children.length / 2));
    const commonCombos = Array.from(comboCounts.entries())
      .filter(([combo, count]) => combo && count >= threshold)
      .sort((left, right) => right[1] - left[1])
      .map(([combo]) => combo);

    let rows = children;
    if (commonCombos.length) {
      rows = children.filter((child) => {
        const childCombo = classNames(child).sort().join(" ");
        return commonCombos.includes(childCombo);
      });
    }

    return rows.filter(validRowElement);
  }

  if (!document.getElementById("pw-kawaldata-style")) {
    const style = document.createElement("style");
    style.id = "pw-kawaldata-style";
    style.textContent = `
      .pw-kawaldata-active-table {
        outline: 3px solid #10b981 !important;
        outline-offset: 2px !important;
      }
      .pw-kawaldata-active-row {
        background: rgba(16, 185, 129, 0.12) !important;
      }
    `;
    document.head.appendChild(style);
  }

  document.querySelectorAll(".pw-kawaldata-active-table").forEach((node) => {
    node.classList.remove("pw-kawaldata-active-table");
  });
  document.querySelectorAll(".pw-kawaldata-active-row").forEach((node) => {
    node.classList.remove("pw-kawaldata-active-row");
  });

  if (!selector) {
    return { activated: false };
  }

  const container = document.querySelector(selector);
  if (!container) {
    return { activated: false };
  }

  const rows = rowAnalysis(container);
  container.classList.add("pw-kawaldata-active-table");
  rows.forEach((row) => row.classList.add("pw-kawaldata-active-row"));
  if (shouldScrollIntoView) {
    container.scrollIntoView({ block: "center", inline: "nearest" });
  }

  return {
    activated: true,
    row_count: rows.length,
  };
}
"""

NEXT_BUTTON_SCRIPT = """
() => {
  const candidates = [];
  const seen = new Set();
  const terms = ["next", "berikut", "selanjutnya", "more", "older", "lanjut"];

  function selectorFor(element) {
    const parts = [];
    let current = element;
    while (current && current.tagName && current.tagName.toLowerCase() !== "html") {
      const tagName = current.tagName.toLowerCase();
      let index = 1;
      let sibling = current;
      while ((sibling = sibling.previousElementSibling)) {
        if (sibling.tagName === current.tagName) {
          index += 1;
        }
      }
      parts.unshift(`${tagName}:nth-of-type(${index})`);
      current = current.parentElement;
      if (current && current.tagName && current.tagName.toLowerCase() === "body") {
        parts.unshift("body");
        break;
      }
    }
    return parts.join(" > ");
  }

  for (const element of Array.from(document.querySelectorAll("a, button"))) {
    const text = (element.innerText || element.textContent || "").replace(/\\s+/g, " ").trim();
    if (!text) {
      continue;
    }
    const lower = text.toLowerCase();
    if (!terms.some((term) => lower.includes(term))) {
      continue;
    }
    const selector = selectorFor(element);
    if (!selector || seen.has(selector)) {
      continue;
    }
    seen.add(selector);
    candidates.push({
      selector,
      text: text.slice(0, 120),
    });
  }

  return candidates.slice(0, 10);
}
"""

SCROLL_SCRIPT = """
(async (selector) => {
  const EXCLUDED = new Set(["script", "style", "meta", "img", "svg", "noscript"]);

  function cleanText(value) {
    return (value || "").replace(/\\s+/g, " ").trim();
  }

  function classNames(element) {
    const raw = typeof element.className === "string"
      ? element.className
      : (element.getAttribute && element.getAttribute("class")) || "";
    return raw
      .split(/\\s+/)
      .map((item) => item.trim())
      .filter(Boolean)
      .filter((item, index, all) => all.indexOf(item) === index);
  }

  function validRowElement(element) {
    if (!element || !(element instanceof Element)) {
      return false;
    }
    if (EXCLUDED.has(element.tagName.toLowerCase())) {
      return false;
    }
    return cleanText(element.innerText || element.textContent).length > 0;
  }

  function rowAnalysis(container) {
    const children = Array.from(container.children).filter(validRowElement);
    const comboCounts = new Map();

    for (const child of children) {
      const combo = classNames(child).sort().join(" ");
      comboCounts.set(combo, (comboCounts.get(combo) || 0) + 1);
    }

    const threshold = Math.max(2, Math.floor(children.length / 2));
    const commonCombos = Array.from(comboCounts.entries())
      .filter(([combo, count]) => combo && count >= threshold)
      .sort((left, right) => right[1] - left[1])
      .map(([combo]) => combo);

    let rows = children;
    if (commonCombos.length) {
      rows = children.filter((child) => {
        const childCombo = classNames(child).sort().join(" ");
        return commonCombos.includes(childCombo);
      });
    }

    return rows.filter(validRowElement);
  }

  function isScrollable(node) {
    if (!node || !(node instanceof Element)) {
      return false;
    }
    const style = window.getComputedStyle(node);
    const overflowY = style.overflowY || "";
    return (
      ["auto", "scroll", "overlay"].includes(overflowY) &&
      node.scrollHeight > node.clientHeight + 20
    );
  }

  function delay(ms) {
    return new Promise((resolve) => setTimeout(resolve, ms));
  }

  let container = selector ? document.querySelector(selector) : null;
  const rows = container ? rowAnalysis(container) : [];
  const lastRow = rows.length ? rows[rows.length - 1] : null;
  let scrollNode = container;

  while (scrollNode && scrollNode !== document.body) {
    if (isScrollable(scrollNode)) {
      break;
    }
    scrollNode = scrollNode.parentElement;
  }

  if (!scrollNode) {
    scrollNode = document.scrollingElement || document.documentElement || document.body;
  }

  const isWindowScroll =
    scrollNode === document.scrollingElement ||
    scrollNode === document.documentElement ||
    scrollNode === document.body;

  const beforeRowCount = rows.length;
  const beforeTop = isWindowScroll ? window.scrollY : scrollNode.scrollTop;
  const viewportHeight = isWindowScroll ? window.innerHeight : scrollNode.clientHeight;
  const delta = Math.max(320, Math.floor(viewportHeight * 0.72));
  const beforeScrollHeight = scrollNode.scrollHeight;
  let currentTop = beforeTop;
  let afterRowCount = beforeRowCount;
  let attempts = 0;
  let deepestTop = beforeTop;
  let requestedTop = beforeTop;

  for (let index = 0; index < 6; index += 1) {
    attempts += 1;
    const nextMaxTop = isWindowScroll
      ? Math.max(0, scrollNode.scrollHeight - window.innerHeight)
      : Math.max(0, scrollNode.scrollHeight - scrollNode.clientHeight);
    requestedTop = Math.min(nextMaxTop, Math.max(requestedTop, deepestTop, currentTop) + delta);

    if (isWindowScroll) {
      window.scrollTo(0, requestedTop);
    } else {
      scrollNode.scrollTop = requestedTop;
    }

    await delay(350);
    currentTop = isWindowScroll ? window.scrollY : scrollNode.scrollTop;
    deepestTop = Math.max(deepestTop, currentTop);
    afterRowCount = container ? rowAnalysis(container).length : 0;

    if (afterRowCount > beforeRowCount) {
      break;
    }

    if (currentTop + 2 < deepestTop && index > 0) {
      break;
    }

    if (currentTop >= nextMaxTop) {
      break;
    }
  }

  let afterScrollHeight = scrollNode.scrollHeight;
  const afterTop = currentTop;
  let maxTop = isWindowScroll
    ? Math.max(0, scrollNode.scrollHeight - window.innerHeight)
    : Math.max(0, scrollNode.scrollHeight - scrollNode.clientHeight);
  let waitedForGrowth = false;

  if (afterTop >= maxTop || afterRowCount <= beforeRowCount) {
    waitedForGrowth = true;
    for (let index = 0; index < 8; index += 1) {
      await delay(300);
      afterRowCount = container ? rowAnalysis(container).length : 0;
      afterScrollHeight = scrollNode.scrollHeight;
      maxTop = isWindowScroll
        ? Math.max(0, scrollNode.scrollHeight - window.innerHeight)
        : Math.max(0, scrollNode.scrollHeight - scrollNode.clientHeight);

      if (afterRowCount > beforeRowCount || afterScrollHeight > beforeScrollHeight) {
        currentTop = isWindowScroll ? window.scrollY : scrollNode.scrollTop;
        break;
      }
    }
  }

  return {
    target: isWindowScroll ? "window" : scrollNode.tagName.toLowerCase(),
    target_class: !isWindowScroll ? ((scrollNode.getAttribute && scrollNode.getAttribute("class")) || "") : "",
    used_last_row: Boolean(lastRow),
    row_count_before: beforeRowCount,
    row_count_after: afterRowCount,
    attempts,
    waited_for_growth: waitedForGrowth,
    scroll_height_before: beforeScrollHeight,
    scroll_height_after: afterScrollHeight,
    before_top: beforeTop,
    after_top: currentTop,
    deepest_top: deepestTop,
    requested_top: requestedTop,
    moved: currentTop > beforeTop,
    reached_end: currentTop >= maxTop && afterRowCount <= beforeRowCount && afterScrollHeight <= beforeScrollHeight,
    max_top: maxTop,
  };
})
"""
