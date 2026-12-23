from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.core.config import get_settings
from app.core.exceptions import AppError
from app.core.logging import get_logger
from app.utils.responses import error_response


logger = get_logger(__name__)


def _apply_cors_headers(request: Request, response):
    """Attach CORS headers to responses produced outside CORSMiddleware.

    The catch-all ``Exception`` handler runs in Starlette's ServerErrorMiddleware,
    which wraps (and therefore runs outside) CORSMiddleware. Without this the
    browser reports a misleading CORS error instead of the real server error.
    """
    origin = request.headers.get("origin")
    if not origin:
        return response
    allowed = get_settings().cors_origins
    if "*" in allowed or origin in allowed:
        if "access-control-allow-origin" not in response.headers:
            response.headers["Access-Control-Allow-Origin"] = origin
        response.headers["Access-Control-Allow-Credentials"] = "true"
        vary = response.headers.get("Vary")
        if not vary:
            response.headers["Vary"] = "Origin"
        elif "origin" not in vary.lower():
            response.headers["Vary"] = f"{vary}, Origin"
    return response


def register_exception_handlers(app: FastAPI) -> None:
    @app.exception_handler(AppError)
    async def app_error_handler(request: Request, exc: AppError):
        logger.error("Application error: %s", exc.message, extra={"error_code": exc.code})
        return _apply_cors_headers(request, error_response(exc.message, exc.code, exc.status_code, exc.details))

    @app.exception_handler(RequestValidationError)
    async def validation_error_handler(request: Request, exc: RequestValidationError):
        logger.warning("Request validation error: %s", exc.errors())
        return _apply_cors_headers(
            request,
            error_response(
                "Malformed request",
                "request_validation_error",
                422,
                {"errors": exc.errors()},
            ),
        )

    @app.exception_handler(StarletteHTTPException)
    async def http_error_handler(request: Request, exc: StarletteHTTPException):
        message = str(exc.detail)
        logger.warning("HTTP error: %s", message)
        return _apply_cors_headers(request, error_response(message, "http_error", exc.status_code))

    @app.exception_handler(Exception)
    async def unhandled_error_handler(request: Request, exc: Exception):
        logger.exception("Unhandled server error")
        return _apply_cors_headers(request, error_response("Internal server error", "internal_error", 500))
