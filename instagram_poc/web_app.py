import json
import sys
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from playwright.sync_api import TimeoutError as PlaywrightTimeoutError

from config import BASE_DIR, PLAYWRIGHT_TIMEOUT_MS, STORAGE_STATE_PATH


HOST = "127.0.0.1"
PORT = 8765
STATIC_DIR = BASE_DIR / "webui"
ROOT_DIR = BASE_DIR.parent
SHARED_SRC = ROOT_DIR / "packages" / "python" / "instagram_scraper_core" / "src"

if str(SHARED_SRC) not in sys.path:
    sys.path.insert(0, str(SHARED_SRC))

from instagram_scraper_core import BrowserSessionSettings, BrowserTableSession


APP_STATE = BrowserTableSession(
    BrowserSessionSettings(
        base_dir=BASE_DIR,
        storage_state_path=STORAGE_STATE_PATH,
        playwright_timeout_ms=PLAYWRIGHT_TIMEOUT_MS,
    )
)


def _json_response(handler: BaseHTTPRequestHandler, status: int, payload: dict[str, Any]) -> None:
    encoded = json.dumps(payload, ensure_ascii=False, indent=2).encode("utf-8")
    handler.send_response(status)
    handler.send_header("Content-Type", "application/json; charset=utf-8")
    handler.send_header("Content-Length", str(len(encoded)))
    handler.end_headers()
    handler.wfile.write(encoded)


def _read_json(handler: BaseHTTPRequestHandler) -> dict[str, Any]:
    length = int(handler.headers.get("Content-Length", "0"))
    raw = handler.rfile.read(length) if length > 0 else b"{}"
    data = json.loads(raw.decode("utf-8"))
    return data if isinstance(data, dict) else {}


def _clean_value(value: Any) -> str:
    return str(value or "").strip()


class KawalDataPlaywrightHandler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        if parsed.path == "/api/status":
            _json_response(self, HTTPStatus.OK, APP_STATE.status())
            return

        if parsed.path in {"/", "/index.html"}:
            self._serve_static("index.html", "text/html; charset=utf-8")
            return

        if parsed.path == "/app.js":
            self._serve_static("app.js", "application/javascript; charset=utf-8")
            return

        if parsed.path == "/styles.css":
            self._serve_static("styles.css", "text/css; charset=utf-8")
            return

        self.send_error(HTTPStatus.NOT_FOUND)

    def do_POST(self) -> None:
        parsed = urlparse(self.path)
        try:
            payload = _read_json(self)
        except json.JSONDecodeError:
            _json_response(self, HTTPStatus.BAD_REQUEST, {"error": "invalid_json"})
            return

        try:
            if parsed.path == "/api/open":
                url = _clean_value(payload.get("url"))
                if not url:
                    _json_response(self, HTTPStatus.BAD_REQUEST, {"error": "url_required"})
                    return
                result = APP_STATE.open(url, headless=bool(payload.get("headless", True)))
                _json_response(self, HTTPStatus.OK, result)
                return

            if parsed.path == "/api/next-table":
                _json_response(self, HTTPStatus.OK, APP_STATE.next_candidate())
                return

            if parsed.path == "/api/prev-table":
                _json_response(self, HTTPStatus.OK, APP_STATE.previous_candidate())
                return

            if parsed.path == "/api/refresh":
                _json_response(self, HTTPStatus.OK, APP_STATE.refresh())
                return

            if parsed.path == "/api/find-next-buttons":
                _json_response(self, HTTPStatus.OK, APP_STATE.find_next_buttons())
                return

            if parsed.path == "/api/set-next-button":
                selector = _clean_value(payload.get("selector"))
                _json_response(self, HTTPStatus.OK, APP_STATE.set_next_button(selector))
                return

            if parsed.path == "/api/click-next":
                _json_response(self, HTTPStatus.OK, APP_STATE.click_next())
                return

            if parsed.path == "/api/scroll-once":
                min_delay = payload.get("min_delay", 1)
                max_delay = payload.get("max_delay", 2)
                _json_response(
                    self,
                    HTTPStatus.OK,
                    APP_STATE.scroll_once(min_delay=min_delay, max_delay=max_delay),
                )
                return

            if parsed.path == "/api/close":
                APP_STATE.close()
                _json_response(self, HTTPStatus.OK, {"closed": True})
                return
        except ValueError as exc:
            _json_response(self, HTTPStatus.BAD_REQUEST, {"error": str(exc)})
            return
        except PlaywrightTimeoutError:
            _json_response(self, HTTPStatus.BAD_REQUEST, {"error": "Playwright timeout"})
            return
        except Exception as exc:
            _json_response(self, HTTPStatus.INTERNAL_SERVER_ERROR, {"error": str(exc)})
            return

        self.send_error(HTTPStatus.NOT_FOUND)

    def log_message(self, format: str, *args: Any) -> None:
        return

    def _serve_static(self, filename: str, content_type: str) -> None:
        path = STATIC_DIR / filename
        if not path.exists():
            self.send_error(HTTPStatus.NOT_FOUND)
            return

        content = path.read_bytes()
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(content)))
        self.end_headers()
        self.wfile.write(content)


def main() -> None:
    STATIC_DIR.mkdir(parents=True, exist_ok=True)
    server = HTTPServer((HOST, PORT), KawalDataPlaywrightHandler)
    print(f"KawalData Playwright app running at http://{HOST}:{PORT}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        APP_STATE.close()
        server.server_close()


if __name__ == "__main__":
    main()

