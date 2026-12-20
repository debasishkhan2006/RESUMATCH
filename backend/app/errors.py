"""Application errors and uniform JSON exception handlers."""

import logging
import re

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from slowapi.errors import RateLimitExceeded
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.config import get_settings

logger = logging.getLogger("resumefit")

# Standardized user-facing messages
MSG_INVALID_RESUME_FORMAT = "Please upload the Resume in valid format"
MSG_INVALID_JD_FORMAT = "Please upload the Job description in valid format"
MSG_RESUME_MISSING = "Please upload your resume."
MSG_JD_MISSING = "Please paste or upload the job description."
MSG_FILE_TOO_LARGE = "File is too large. Maximum size is 5 MB."
MSG_UNREADABLE_FILE = (
    "We couldn't read any text from this file, even after scanning it. "
    "Please upload a clearer PDF or DOCX."
)
MSG_NOT_A_RESUME = "This file doesn't look like a resume."
MSG_NOT_A_JD = "This doesn't look like a job description."
MSG_OFF_TOPIC = "I cannot answer this question."
MSG_LLM_BUSY = "Server is busy. Please try again later."
MSG_RATE_LIMITED = "Too many requests. Please wait a moment."
MSG_DAILY_LIMIT = "The service has reached its daily limit. Please try again tomorrow."
MSG_SERVER_ERROR = "Something went wrong. Please try again."


class AppError(Exception):
    """Structured error mapped to a safe JSON API response."""

    def __init__(self, code: str, message: str, status_code: int = 400) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code


def _cors_headers_for_request(request: Request) -> dict[str, str]:
    """Attach matching CORS headers even on outer exception responses."""
    origin = request.headers.get("origin")
    if not origin:
        return {}
    settings = get_settings()
    allowed = False
    if origin in settings.cors_origins:
        allowed = True
    elif settings.cors_origin_regex:
        try:
            if re.fullmatch(settings.cors_origin_regex, origin):
                allowed = True
        except re.error:
            allowed = False
    if not allowed:
        return {}
    return {
        "Access-Control-Allow-Origin": origin,
        "Vary": "Origin",
    }


def error_response(
    request: Request,
    code: str,
    message: str,
    status_code: int,
) -> JSONResponse:
    headers = {"X-Content-Type-Options": "nosniff"}
    headers.update(_cors_headers_for_request(request))
    return JSONResponse(
        status_code=status_code,
        content={"error": {"code": code, "message": message}},
        headers=headers,
    )


def register_exception_handlers(app: FastAPI) -> None:
    """Register handlers so clients never receive HTML errors or stack traces."""

    @app.exception_handler(AppError)
    async def handle_app_error(request: Request, exc: AppError) -> JSONResponse:
        return error_response(request, exc.code, exc.message, exc.status_code)

    @app.exception_handler(RateLimitExceeded)
    async def handle_rate_limit(request: Request, exc: RateLimitExceeded) -> JSONResponse:
        return error_response(request, "RATE_LIMITED", MSG_RATE_LIMITED, 429)

    @app.exception_handler(RequestValidationError)
    async def handle_validation_error(
        request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        # Map missing required multipart fields cleanly without exposing Pydantic details.
        for err in exc.errors():
            loc = err.get("loc", ())
            if "resume_file" in loc:
                return error_response(request, "RESUME_MISSING", MSG_RESUME_MISSING, 400)
        return error_response(request, "INVALID_REQUEST", "Please check your inputs and try again.", 400)

    @app.exception_handler(StarletteHTTPException)
    async def handle_http_exception(
        request: Request, exc: StarletteHTTPException
    ) -> JSONResponse:
        if exc.status_code == 404:
            return error_response(request, "NOT_FOUND", "Endpoint not found.", 404)
        if exc.status_code == 413:
            return error_response(request, "FILE_TOO_LARGE", MSG_FILE_TOO_LARGE, 413)
        if exc.status_code == 429:
            return error_response(request, "RATE_LIMITED", MSG_RATE_LIMITED, 429)
        return error_response(request, "SERVER_ERROR", MSG_SERVER_ERROR, exc.status_code)

    @app.exception_handler(Exception)
    async def handle_unexpected_error(request: Request, exc: Exception) -> JSONResponse:
        # Log only the exception type — never document content or request payloads.
        logger.error("Unhandled exception type=%s path=%s", type(exc).__name__, request.url.path)
        return error_response(request, "SERVER_ERROR", MSG_SERVER_ERROR, 500)
