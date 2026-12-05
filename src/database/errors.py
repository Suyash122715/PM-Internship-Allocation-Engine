"""
Framework-Agnostic Persistence & Domain Exceptions
==================================================
Defined in `src.database` so repositories and background workers never import `src.api`
or `fastapi`, preventing circular imports when workers initialize independently.
`src.api.errors` re-exports `APIError` for FastAPI exception handling.
"""

from __future__ import annotations

from http import HTTPStatus
from typing import Any, Optional


class APIError(Exception):
    """Base application / repository error mapped cleanly to HTTP error responses in API handlers."""

    def __init__(
        self,
        message: str,
        status_code: int = int(HTTPStatus.INTERNAL_SERVER_ERROR),
        code: str = "INTERNAL_ERROR",
        details: Optional[Any] = None,
    ):
        super().__init__(message)
        self.message = message
        self.status_code = int(status_code)
        self.code = code
        self.details = details
