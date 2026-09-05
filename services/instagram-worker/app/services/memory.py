from __future__ import annotations

import os
from pathlib import Path
from typing import Any

CHROMIUM_PROCESS_MARKERS = (
    "chromium",
    "chrome",
    "chrome_crashpad",
)


def instagram_memory_state(
    *,
    job_id: str,
    status: dict[str, Any],
    result: dict[str, Any] | None = None,
) -> dict[str, Any]:
    process_tree = _process_tree()
    current_pid = os.getpid()
    child_pids = _descendant_pids(current_pid, process_tree)
    child_rss_kb = sum(_rss_kb(pid) for pid in child_pids)
    chromium_process_count = sum(
        1
        for pid in child_pids
        if any(marker in _cmdline(pid).lower() for marker in CHROMIUM_PROCESS_MARKERS)
    )
    return {
        "job_id": job_id,
        "worker_pid": current_pid,
        "rss_mb": _round_mb(_rss_kb(current_pid)),
        "child_rss_mb": _round_mb(child_rss_kb),
        "chromium_process_count": chromium_process_count,
        "has_browser": bool(status.get("has_browser")),
        "has_context": bool(status.get("has_context")),
        "has_page": bool(status.get("has_page")),
        "crawled_content_count": _count_rows(result, mode="post"),
        "crawled_comment_count": _count_rows(result, mode="comment"),
        "raw_rows_count": len((result or {}).get("raw_rows") or []),
        "processing_rows_count": len((result or {}).get("processing_rows") or []),
    }


def _count_rows(result: dict[str, Any] | None, *, mode: str) -> int:
    if not result or result.get("extraction_mode") != mode:
        return 0
    return int(result.get("extracted_row_count") or 0)


def _round_mb(kb: int) -> float:
    return round(kb / 1024, 2)


def _process_tree() -> dict[int, list[int]]:
    tree: dict[int, list[int]] = {}
    for stat_path in Path("/proc").glob("[0-9]*/stat"):
        try:
            raw = stat_path.read_text(encoding="utf-8", errors="replace")
            parts = raw.rsplit(")", maxsplit=1)[1].strip().split()
            ppid = int(parts[1])
            pid = int(stat_path.parent.name)
        except (IndexError, OSError, ValueError):
            continue
        tree.setdefault(ppid, []).append(pid)
    return tree


def _descendant_pids(pid: int, tree: dict[int, list[int]]) -> list[int]:
    descendants: list[int] = []
    stack = list(tree.get(pid, []))
    while stack:
        child_pid = stack.pop()
        descendants.append(child_pid)
        stack.extend(tree.get(child_pid, []))
    return descendants


def _rss_kb(pid: int) -> int:
    try:
        for line in Path(f"/proc/{pid}/status").read_text(encoding="utf-8", errors="replace").splitlines():
            if line.startswith("VmRSS:"):
                parts = line.split()
                return int(parts[1]) if len(parts) > 1 else 0
    except (OSError, ValueError):
        return 0
    return 0


def _cmdline(pid: int) -> str:
    try:
        return Path(f"/proc/{pid}/cmdline").read_text(encoding="utf-8", errors="replace").replace("\x00", " ")
    except OSError:
        return ""
