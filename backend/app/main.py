"""FastAPI application entrypoint for ResumeFit API."""

import logging

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response
from starlette.middleware.base import BaseHTTPMiddleware

from app.config import get_settings
from app.errors import MSG_FILE_TOO_LARGE, error_response, register_exception_handlers
from app.limits import limiter
from app.routers.analysis import router as analysis_router
from app.schemas import HealthResponse

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s %(message)s",
)

settings = get_settings()

app = FastAPI(
    title=f"{settings.app_name} API",
    docs_url=None if settings.is_production else "/docs",
    redoc_url=None if settings.is_production else "/redoc",
    openapi_url=None if settings.is_production else "/openapi.json",
)

app.state.limiter = limiter


class SecurityAndSizeMiddleware(BaseHTTPMiddleware):
    """Add nosniff header and reject oversized multipart requests before reading body."""

    async def dispatch(self, request: Request, call_next) -> Response:
        if request.method == "POST" and request.url.path == "/api/analysis":
            content_length = request.headers.get("content-length")
            if content_length:
                try:
                    if int(content_length) > settings.max_request_bytes:
                        return error_response(
                            request,
                            "FILE_TOO_LARGE",
                            MSG_FILE_TOO_LARGE,
                            status_code=413,
                        )
                except ValueError:
                    pass

        response = await call_next(request)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        return response


app.add_middleware(SecurityAndSizeMiddleware)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_origin_regex=settings.cors_origin_regex,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["*"],
    allow_credentials=False,
)

register_exception_handlers(app)
app.include_router(analysis_router)


@app.get("/api/health", response_model=HealthResponse, tags=["health"])
async def health_check() -> HealthResponse:
    """Fast health check endpoint used by Render and frontend wake-up ping."""
    return HealthResponse(status="ok")
