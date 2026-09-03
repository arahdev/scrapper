from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

from fastapi import HTTPException, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

DEFAULT_ERROR_CODE = "ERROR"
DEFAULT_VALIDATION_CODE = "VALIDATION_ERROR"


def _build_response_body(
    *,
    success: bool,
    message: str,
    data: Any = None,
    meta: Any = None,
    errors: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    return {
        "success": success,
        "message": message,
        "data": data,
        "meta": meta,
        "errors": errors,
    }


def _json_response(
    body: dict[str, Any],
    status_code: int,
    *,
    headers: Mapping[str, str] | None = None,
) -> JSONResponse:
    return JSONResponse(status_code=status_code, content=jsonable_encoder(body), headers=headers)


def success_response(
    data: Any = None,
    *,
    message: str = "OK",
    meta: Any = None,
    status_code: int = 200,
) -> JSONResponse:
    try:
        from app.features.portal.audit.context import capture_success_response

        capture_success_response(data)
    except Exception:
        pass
    return _json_response(
        _build_response_body(
            success=True,
            message=message,
            data=data,
            meta=meta,
            errors=None,
        ),
        status_code,
    )


def created_response(
    data: Any = None,
    *,
    message: str = "Created",
    meta: Any = None,
) -> JSONResponse:
    return success_response(data, message=message, meta=meta, status_code=201)


def paginated_response(
    data: Any,
    *,
    meta: dict[str, Any],
    message: str = "OK",
    status_code: int = 200,
) -> JSONResponse:
    return success_response(data, message=message, meta=meta, status_code=status_code)


def error_response(
    *,
    message: str,
    status_code: int,
    errors: list[dict[str, Any]] | None = None,
    meta: Any = None,
    headers: Mapping[str, str] | None = None,
) -> JSONResponse:
    return _json_response(
        _build_response_body(
            success=False,
            message=message,
            data=None,
            meta=meta,
            errors=errors,
        ),
        status_code,
        headers=headers,
    )


def not_found_response(
    message: str = "Data tidak ditemukan",
    *,
    errors: list[dict[str, Any]] | None = None,
) -> JSONResponse:
    return error_response(message=message, status_code=404, errors=errors)


def validation_error_response(
    message: str = "Validasi gagal",
    *,
    errors: list[dict[str, Any]] | None = None,
) -> JSONResponse:
    return error_response(message=message, status_code=422, errors=errors or [])


def _format_error_item(
    *,
    field: str | None,
    message: str,
    code: str,
) -> dict[str, Any]:
    return {
        "field": field,
        "message": message,
        "code": code,
    }


def _normalize_http_exception_errors(detail: Any) -> tuple[str, list[dict[str, Any]] | None]:
    if isinstance(detail, str):
        return detail, None

    if isinstance(detail, Mapping):
        message = str(detail.get("message") or "Request gagal")
        raw_errors = detail.get("errors")
        if isinstance(raw_errors, Sequence) and not isinstance(raw_errors, (str, bytes)):
            errors = []
            for item in raw_errors:
                if isinstance(item, Mapping):
                    errors.append(
                        _format_error_item(
                            field=str(item.get("field")) if item.get("field") is not None else None,
                            message=str(item.get("message") or message),
                            code=str(item.get("code") or DEFAULT_ERROR_CODE),
                        )
                    )
            return message, errors or None
        return message, None

    if isinstance(detail, Sequence) and not isinstance(detail, (str, bytes)):
        errors = []
        for item in detail:
            if isinstance(item, Mapping):
                errors.append(
                    _format_error_item(
                        field=str(item.get("field")) if item.get("field") is not None else None,
                        message=str(item.get("message") or "Request gagal"),
                        code=str(item.get("code") or DEFAULT_ERROR_CODE),
                    )
                )
            else:
                errors.append(
                    _format_error_item(
                        field=None,
                        message=str(item),
                        code=DEFAULT_ERROR_CODE,
                    )
                )
        return "Request gagal", errors or None

    return "Request gagal", None


def _format_validation_field(loc: Sequence[Any]) -> str | None:
    filtered = [str(part) for part in loc if part not in {"body", "query", "path"}]
    return ".".join(filtered) if filtered else None


def _normalize_validation_errors(exc: RequestValidationError) -> list[dict[str, Any]]:
    return [
        _format_error_item(
            field=_format_validation_field(error.get("loc", ())),
            message=str(error.get("msg") or "Input tidak valid"),
            code=DEFAULT_VALIDATION_CODE,
        )
        for error in exc.errors()
    ]


async def http_exception_handler(_: Request, exc: HTTPException) -> JSONResponse:
    message, errors = _normalize_http_exception_errors(exc.detail)
    return error_response(
        message=message,
        status_code=exc.status_code,
        errors=errors,
        headers=exc.headers,
    )


async def request_validation_exception_handler(
    _: Request,
    exc: RequestValidationError,
) -> JSONResponse:
    return validation_error_response(errors=_normalize_validation_errors(exc))


async def unhandled_exception_handler(
    request: Request,
    exc: Exception,
    *,
    logger: Any,
) -> JSONResponse:
    logger.exception("Unhandled API error on %s %s", request.method, request.url.path, exc_info=exc)
    return error_response(
        message="Terjadi kesalahan pada server.",
        status_code=500,
        errors=[
            _format_error_item(
                field=None,
                message="Silakan coba lagi dalam beberapa saat.",
                code="INTERNAL_SERVER_ERROR",
            )
        ],
    )
