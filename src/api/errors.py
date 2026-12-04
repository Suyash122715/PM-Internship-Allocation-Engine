"""
API Error Handling and Exception Handlers
=========================================
Provides structured, sanitized error responses conforming to PMIS governance.
Ensures internal database details, raw stack traces, and secrets are never leaked.
"""

from __future__ import annotations
import logging
from typing import Any, Dict, Optional

from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

logger = logging.getLogger("pmis.api.errors")


class APIError(Exception):
    """Base application API error."""
    def __init__(
        self,
        message: str,
        status_code: int = status.HTTP_500_INTERNAL_SERVER_ERROR,
        code: str = "INTERNAL_ERROR",
        details: Optional[Any] = None,
    ):
        super().__init__(message)
        self.message = message
        self.status_code = status_code
        self.code = code
        self.details = details


class RunNotFoundError(APIError):
    def __init__(self, run_id: str):
        super().__init__(
            message=f"Allocation run '{run_id}' not found.",
            status_code=status.HTTP_404_NOT_FOUND,
            code="RUN_NOT_FOUND",
        )


class RunStillInProgressError(APIError):
    def __init__(self, run_id: str, current_status: str):
        super().__init__(
            message=(
                f"Allocation run '{run_id}' is still in progress (status: '{current_status}'). "
                f"Results are not yet available."
            ),
            status_code=status.HTTP_400_BAD_REQUEST,
            code="RUN_STILL_IN_PROGRESS",
        )


class RunFailedError(APIError):
    def __init__(self, run_id: str, error_message: Optional[str] = None):
        super().__init__(
            message=f"Allocation run '{run_id}' has failed. Error: {error_message or 'Unknown failure'}",
            status_code=status.HTTP_400_BAD_REQUEST,
            code="RUN_FAILED",
        )


class RunConflictError(APIError):
    def __init__(self, message: str):
        super().__init__(
            message=message,
            status_code=status.HTTP_409_CONFLICT,
            code="RUN_CONFLICT",
        )


def format_error_response(
    status_code: int,
    code: str,
    message: str,
    correlation_id: Optional[str] = None,
    details: Optional[Any] = None,
) -> JSONResponse:
    """Builds a standardized error response dictionary."""
    content: Dict[str, Any] = {
        "error": {
            "code": code,
            "message": message,
            "status_code": status_code,
        }
    }
    if correlation_id:
        content["error"]["correlation_id"] = correlation_id
    if details is not None:
        content["error"]["details"] = details

    return JSONResponse(status_code=status_code, content=content)


def register_exception_handlers(app: FastAPI) -> None:
    """Registers global exception handlers for the FastAPI application."""

    @app.exception_handler(APIError)
    async def handle_api_error(request: Request, exc: APIError) -> JSONResponse:
        correlation_id = getattr(request.state, "correlation_id", None)
        return format_error_response(
            status_code=exc.status_code,
            code=exc.code,
            message=exc.message,
            correlation_id=correlation_id,
            details=exc.details,
        )

    @app.exception_handler(StarletteHTTPException)
    async def handle_http_exception(request: Request, exc: StarletteHTTPException) -> JSONResponse:
        correlation_id = getattr(request.state, "correlation_id", None)
        code = "HTTP_ERROR"
        if exc.status_code == status.HTTP_401_UNAUTHORIZED:
            code = "UNAUTHORIZED"
        elif exc.status_code == status.HTTP_403_FORBIDDEN:
            code = "FORBIDDEN"
        elif exc.status_code == status.HTTP_404_NOT_FOUND:
            code = "NOT_FOUND"

        return format_error_response(
            status_code=exc.status_code,
            code=code,
            message=str(exc.detail),
            correlation_id=correlation_id,
        )

    @app.exception_handler(RequestValidationError)
    async def handle_validation_error(request: Request, exc: RequestValidationError) -> JSONResponse:
        correlation_id = getattr(request.state, "correlation_id", None)
        # Format validation error messages cleanly
        errors = []
        for err in exc.errors():
            loc = " -> ".join(str(p) for p in err.get("loc", []))
            msg = err.get("msg", "Validation error")
            errors.append(f"{loc}: {msg}")

        return format_error_response(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            code="VALIDATION_ERROR",
            message="Request validation failed.",
            correlation_id=correlation_id,
            details=errors,
        )

    @app.exception_handler(Exception)
    async def handle_generic_exception(request: Request, exc: Exception) -> JSONResponse:
        correlation_id = getattr(request.state, "correlation_id", None)
        logger.exception("Unhandled server exception on %s: %s", request.url.path, exc)
        # Crucial security requirement: Never leak internal error messages or stack traces
        return format_error_response(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            code="INTERNAL_SERVER_ERROR",
            message="An unexpected server error occurred. Please contact the system administrator.",
            correlation_id=correlation_id,
        )
