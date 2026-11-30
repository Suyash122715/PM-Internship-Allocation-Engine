"""
API Middleware
==============
Handles request correlation tracking, execution timing, and structured logging.
"""

from __future__ import annotations
import time
import uuid
import logging
from typing import Callable
from fastapi import Request, Response
from starlette.middleware.base import BaseHTTPMiddleware

logger = logging.getLogger("pmis.api.middleware")


class RequestCorrelationMiddleware(BaseHTTPMiddleware):
    """
    Assigns or preserves a unique X-Correlation-ID for every incoming HTTP request.
    Appends execution latency to response headers and request state.
    """

    async def dispatch(self, request: Request, call_next: Callable) -> Response:
        # Check incoming headers for existing correlation ID
        correlation_id = (
            request.headers.get("X-Correlation-ID")
            or request.headers.get("X-Request-ID")
            or f"req-{uuid.uuid4().hex[:12]}"
        )
        request.state.correlation_id = correlation_id

        start_time = time.perf_counter()
        try:
            response = await call_next(request)
        except Exception:
            raise
        finally:
            elapsed_ms = (time.perf_counter() - start_time) * 1000.0

        response.headers["X-Correlation-ID"] = correlation_id
        response.headers["X-Response-Time-Ms"] = f"{elapsed_ms:.2f}"
        return response
