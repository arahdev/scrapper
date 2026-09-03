from __future__ import annotations

import ipaddress
import socket
from urllib import error, request
from urllib.parse import urljoin, urlparse

from fastapi.responses import Response

from app.config import settings
from app.services.media_storage import read_public_media_object

MAX_REDIRECTS = 3
READ_CHUNK_SIZE = 64 * 1024
SUPPORTED_MEDIA_CONTENT_TYPES = {
    "image/avif",
    "image/gif",
    "image/jpeg",
    "image/png",
    "image/webp",
    "video/mp4",
    "video/quicktime",
    "video/webm",
}
BLOCKED_IP_NETWORKS = tuple(
    ipaddress.ip_network(network)
    for network in (
        "127.0.0.0/8",
        "10.0.0.0/8",
        "172.16.0.0/12",
        "192.168.0.0/16",
        "169.254.0.0/16",
        "::1/128",
        "fc00::/7",
        "fe80::/10",
    )
)


class MediaProxyError(Exception):
    def __init__(self, status_code: int, detail: str) -> None:
        super().__init__(detail)
        self.status_code = status_code
        self.detail = detail


class _NoRedirectHandler(request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):  # type: ignore[no-untyped-def]
        return None


_opener = request.build_opener(_NoRedirectHandler)


def fetch_content_media(source: str) -> Response:
    if _is_remote_url(source):
        return fetch_remote_content_media(source)
    return fetch_stored_content_media(source)


def fetch_stored_content_media(object_path: str) -> Response:
    try:
        content, content_type = read_public_media_object(object_path)
        _validate_supported_content_type(content_type)
        _validate_content_size(len(content))
    except MediaProxyError:
        raise
    except ValueError as exc:
        raise MediaProxyError(400, str(exc)) from exc
    except FileNotFoundError as exc:
        raise MediaProxyError(404, "Media tidak ditemukan.") from exc
    except Exception as exc:
        raise MediaProxyError(502, f"Gagal mengambil media dari storage: {exc}") from exc

    return _media_response(content, content_type)


def fetch_remote_content_media(source_url: str) -> Response:
    current_url = source_url
    for redirect_count in range(MAX_REDIRECTS + 1):
        _validate_fetch_url(current_url)
        req = request.Request(
            current_url,
            headers={
                "User-Agent": "Mozilla/5.0",
                "Referer": "https://www.instagram.com/",
            },
        )
        try:
            with _open_url(req, timeout=settings.media_download_timeout_seconds) as remote_response:
                status = int(getattr(remote_response, "status", 200) or 200)
                if 300 <= status < 400:
                    current_url = _redirect_url(current_url, remote_response.headers, redirect_count)
                    continue
                if status >= 400:
                    raise MediaProxyError(502, f"Gagal mengambil media: HTTP {status}")
                content_type = remote_response.headers.get("Content-Type", "")
                _validate_supported_content_type(content_type)
                content_length = remote_response.headers.get("Content-Length")
                if content_length:
                    try:
                        _validate_content_size(int(content_length))
                    except ValueError as exc:
                        raise MediaProxyError(502, "Header ukuran media tidak valid.") from exc
                content = _read_limited(remote_response)
                return _media_response(content, content_type)
        except error.HTTPError as exc:
            if 300 <= exc.code < 400 and exc.headers.get("Location"):
                current_url = _redirect_url(current_url, exc.headers, redirect_count)
                continue
            raise MediaProxyError(502, f"Gagal mengambil media: HTTP {exc.code}") from exc
        except MediaProxyError:
            raise
        except (TimeoutError, error.URLError) as exc:
            raise MediaProxyError(502, f"Gagal mengambil media: {exc}") from exc
        except Exception as exc:
            raise MediaProxyError(502, f"Gagal mengambil media: {exc}") from exc

    raise MediaProxyError(502, "Redirect media terlalu banyak.")


def _open_url(req: request.Request, *, timeout: float):
    return _opener.open(req, timeout=timeout)


def _is_remote_url(value: str) -> bool:
    return value.lower().startswith(("http://", "https://"))


def _validate_fetch_url(url: str) -> None:
    parsed = urlparse(url)
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        raise MediaProxyError(400, "URL media tidak valid.")
    try:
        port = parsed.port or (443 if parsed.scheme == "https" else 80)
    except ValueError as exc:
        raise MediaProxyError(400, "URL media tidak valid.") from exc
    _validate_public_host(parsed.hostname, port)


def _validate_public_host(hostname: str, port: int) -> None:
    literal_ip = _parse_ip_address(hostname)
    if literal_ip is not None:
        _validate_public_ip(literal_ip)
        return

    try:
        results = socket.getaddrinfo(hostname, port, type=socket.SOCK_STREAM)
    except (OSError, UnicodeError) as exc:
        raise MediaProxyError(400, "Host media tidak dapat di-resolve.") from exc

    addresses = {_parse_ip_address(result[4][0]) for result in results}
    addresses.discard(None)
    if not addresses:
        raise MediaProxyError(400, "Host media tidak dapat di-resolve.")
    for address in addresses:
        _validate_public_ip(address)


def _parse_ip_address(value: str) -> ipaddress.IPv4Address | ipaddress.IPv6Address | None:
    try:
        return ipaddress.ip_address(value)
    except ValueError:
        return None


def _validate_public_ip(address: ipaddress.IPv4Address | ipaddress.IPv6Address) -> None:
    if isinstance(address, ipaddress.IPv6Address) and address.ipv4_mapped is not None:
        mapped_address: ipaddress.IPv4Address | ipaddress.IPv6Address = address.ipv4_mapped
    else:
        mapped_address = address
    if any(mapped_address in network for network in BLOCKED_IP_NETWORKS):
        raise MediaProxyError(400, "Host media mengarah ke alamat jaringan internal.")


def _redirect_url(current_url: str, headers, redirect_count: int) -> str:  # type: ignore[no-untyped-def]
    if redirect_count >= MAX_REDIRECTS:
        raise MediaProxyError(502, "Redirect media terlalu banyak.")
    location = headers.get("Location")
    if not location:
        raise MediaProxyError(502, "Redirect media tidak valid.")
    return urljoin(current_url, location)


def _validate_supported_content_type(content_type: str) -> None:
    normalized = content_type.split(";", 1)[0].strip().lower()
    if normalized not in SUPPORTED_MEDIA_CONTENT_TYPES:
        raise MediaProxyError(415, "Tipe media tidak didukung.")


def _validate_content_size(size_bytes: int) -> None:
    if size_bytes > settings.media_proxy_max_bytes:
        raise MediaProxyError(413, "Ukuran media terlalu besar.")


def _read_limited(remote_response) -> bytes:  # type: ignore[no-untyped-def]
    content = bytearray()
    while True:
        chunk = remote_response.read(READ_CHUNK_SIZE)
        if not chunk:
            break
        content.extend(chunk)
        _validate_content_size(len(content))
    return bytes(content)


def _media_response(content: bytes, content_type: str) -> Response:
    media_type = content_type.split(";", 1)[0].strip().lower()
    return Response(
        content=content,
        media_type=media_type,
        headers={"Cache-Control": "public, max-age=3600"},
    )
