"""Safe API error handling."""

import logging
import re
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette import status

logger = logging.getLogger(__name__)

_PUBLIC_LOCATION_PARTS = {
    "body",
    "news",
    "company_name",
    "location",
    "industry",
    "title",
    "text",
    "source_url",
    "published_at",
}
_SENSITIVE_PATTERNS = (
    re.compile(r"OPENROUTER_API_KEY\s*=\s*\S+", re.IGNORECASE),
    re.compile(r"sk-[A-Za-z0-9_-]{8,}"),
    re.compile(r"postgresql://\S+", re.IGNORECASE),
    re.compile(r"redis://\S+", re.IGNORECASE),
)


def register_error_handlers(app: FastAPI) -> None:
    app.add_exception_handler(RequestValidationError, request_validation_error_handler)
    app.add_exception_handler(Exception, unhandled_error_handler)


async def request_validation_error_handler(
    request: Request,
    exc: RequestValidationError,
) -> JSONResponse:
    details = [_safe_validation_error(error) for error in exc.errors()]

    logger.info(
        "API request validation failed",
        extra={
            "method": request.method,
            "path": request.url.path,
            "error_count": len(details),
        },
    )

    return JSONResponse(
        status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        content={
            "error": {
                "code": "validation_error",
                "message": "Request validation failed.",
                "details": details,
            },
        },
    )


async def unhandled_error_handler(request: Request, exc: Exception) -> JSONResponse:
    logger.error(
        "Unhandled API error",
        extra={
            "method": request.method,
            "path": request.url.path,
            "error_type": type(exc).__name__,
        },
    )

    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content={
            "error": {
                "code": "internal_error",
                "message": "Internal server error.",
            },
        },
    )


def _safe_validation_error(error: dict[str, Any]) -> dict[str, Any]:
    return {
        "type": _redact_sensitive_text(str(error.get("type", "validation_error"))),
        "message": _redact_sensitive_text(str(error.get("msg", "Invalid request."))),
        "location": _safe_location(error.get("loc", ())),
    }


def _safe_location(location: Any) -> list[str | int]:
    if not isinstance(location, tuple | list):
        return []

    safe_parts: list[str | int] = []
    for part in location:
        if isinstance(part, int):
            safe_parts.append(part)
            continue

        text_part = str(part)
        if text_part in _PUBLIC_LOCATION_PARTS:
            safe_parts.append(text_part)
        else:
            safe_parts.append("<field>")

    return safe_parts


def _redact_sensitive_text(value: str) -> str:
    redacted = value
    for pattern in _SENSITIVE_PATTERNS:
        redacted = pattern.sub("<redacted>", redacted)
    return redacted
