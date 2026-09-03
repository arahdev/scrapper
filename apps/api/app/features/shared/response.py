from __future__ import annotations

from typing import Any, Generic, TypeVar

from pydantic import BaseModel, Field

T = TypeVar("T")


class ApiErrorDetail(BaseModel):
    field: str | None = Field(default=None, description="Field terkait error jika tersedia.")
    message: str = Field(description="Pesan error yang ditampilkan ke client.")
    code: str = Field(description="Kode error yang stabil untuk dipakai frontend.")


class ApiSuccessResponse(BaseModel, Generic[T]):
    success: bool = Field(default=True)
    message: str
    data: T
    meta: dict[str, Any] | None = None
    errors: None = None


class ApiErrorResponse(BaseModel):
    success: bool = Field(default=False)
    message: str
    data: None = None
    meta: dict[str, Any] | None = None
    errors: list[ApiErrorDetail] | None = None


STANDARD_ERROR_RESPONSES = {
    400: {"model": ApiErrorResponse, "description": "Bad Request"},
    401: {"model": ApiErrorResponse, "description": "Unauthorized"},
    403: {"model": ApiErrorResponse, "description": "Forbidden"},
    404: {"model": ApiErrorResponse, "description": "Not Found"},
    409: {"model": ApiErrorResponse, "description": "Conflict"},
    429: {"model": ApiErrorResponse, "description": "Too Many Requests"},
    422: {"model": ApiErrorResponse, "description": "Validation Error"},
    500: {"model": ApiErrorResponse, "description": "Internal Server Error"},
    502: {"model": ApiErrorResponse, "description": "Bad Gateway"},
}
