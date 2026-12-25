"""Synchronous HTTP client for PMIS FastAPI read-only endpoints."""

from __future__ import annotations

from dataclasses import dataclass
import logging
from typing import Any, Dict, Optional
from urllib.parse import urlparse

import httpx

logger = logging.getLogger("pmis.slack_bot.api_client")

DEFAULT_TIMEOUT = httpx.Timeout(connect=3.0, read=5.0, write=5.0, pool=5.0)


@dataclass(frozen=True)
class ApiResult:
    """Normalized outcome of a read-only FastAPI call."""

    ok: bool
    status_code: Optional[int] = None
    data: Optional[Dict[str, Any]] = None
    error_type: Optional[str] = None
    error_message: Optional[str] = None


def _validate_base_url(base_url: str) -> str:
    """Validate that base_url is an HTTP(S) URL without trailing slash."""
    cleaned = (base_url or "").strip().rstrip("/")
    parsed = urlparse(cleaned)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        raise ValueError(
            "PMIS_API_URL must be a valid http:// or https:// URL."
        )
    return cleaned


def _extract_error_message(response: httpx.Response) -> str:
    """Extract a sanitized error message from a non-2xx FastAPI response."""
    status = response.status_code
    if status == 401:
        return "Authentication required (HTTP 401)."
    if status == 403:
        return "Access forbidden (HTTP 403)."

    try:
        payload = response.json()
    except ValueError:
        payload = None

    if isinstance(payload, dict):
        error_obj = payload.get("error")
        if isinstance(error_obj, dict):
            msg = error_obj.get("message")
            if isinstance(msg, str) and msg.strip():
                return f"{msg.strip()} (HTTP {status})"
        detail = payload.get("detail")
        if isinstance(detail, str) and detail.strip():
            return f"{detail.strip()} (HTTP {status})"

    return f"Backend returned HTTP {status}."


def _resolve_default_base_url() -> str:
    """Read PMIS_API_URL from the existing slack_bot.config module."""
    from slack_bot.config import PMIS_API_URL

    return PMIS_API_URL


class PMISApiClient:
    """HTTP boundary between the synchronous Slack Bolt bot and FastAPI."""

    def __init__(
        self,
        base_url: Optional[str] = None,
        timeout: Optional[httpx.Timeout] = None,
        client: Optional[httpx.Client] = None,
    ) -> None:
        raw_url = base_url if base_url is not None else _resolve_default_base_url()
        self.base_url = _validate_base_url(raw_url)
        self.timeout = timeout or DEFAULT_TIMEOUT
        self._client = client

    def _get_json(self, path: str, allowed_statuses: tuple[int, ...] = (200,)) -> ApiResult:
        """Execute a GET request with finite timeouts and normalized errors."""
        try:
            if self._client is not None:
                response = self._client.get(
                    f"{self.base_url}{path}",
                    timeout=self.timeout,
                )
            else:
                with httpx.Client(timeout=self.timeout) as client:
                    response = client.get(f"{self.base_url}{path}")
        except httpx.TimeoutException:
            logger.warning("PMIS API request timed out for path=%s", path)
            return ApiResult(
                ok=False,
                error_type="timeout",
                error_message="Request to PMIS API timed out.",
            )
        except httpx.ConnectError:
            logger.warning("PMIS API connection failed for path=%s", path)
            return ApiResult(
                ok=False,
                error_type="connection_error",
                error_message="Unable to connect to PMIS API.",
            )
        except httpx.RequestError:
            logger.warning("PMIS API request error for path=%s", path)
            return ApiResult(
                ok=False,
                error_type="connection_error",
                error_message="Network error while contacting PMIS API.",
            )

        if response.status_code not in allowed_statuses:
            logger.warning(
                "PMIS API unexpected status=%s for path=%s",
                response.status_code,
                path,
            )
            return ApiResult(
                ok=False,
                status_code=response.status_code,
                error_type="http_error",
                error_message=_extract_error_message(response),
            )

        try:
            payload = response.json()
        except ValueError:
            logger.warning("PMIS API returned invalid JSON for path=%s", path)
            return ApiResult(
                ok=False,
                status_code=response.status_code,
                error_type="invalid_json",
                error_message="PMIS API returned invalid JSON.",
            )

        if not isinstance(payload, dict):
            logger.warning("PMIS API returned non-object JSON for path=%s", path)
            return ApiResult(
                ok=False,
                status_code=response.status_code,
                error_type="malformed_response",
                error_message="PMIS API returned an unexpected response format.",
            )

        return ApiResult(
            ok=True,
            status_code=response.status_code,
            data=payload,
        )

    def get_health(self) -> ApiResult:
        """Query GET /health and validate the HealthResponse shape."""
        result = self._get_json("/health", allowed_statuses=(200,))
        if not result.ok or result.data is None:
            return result

        status = result.data.get("status")
        db_connected = result.data.get("database_connected")
        if not isinstance(status, str) or not isinstance(db_connected, bool):
            logger.warning("PMIS API /health payload missing required fields")
            return ApiResult(
                ok=False,
                status_code=result.status_code,
                error_type="malformed_response",
                error_message="Health response is missing required fields.",
            )

        return result

    def get_readiness(self) -> ApiResult:
        """Query GET /ready (accepts 200 or structured 503 readiness payload)."""
        result = self._get_json("/ready", allowed_statuses=(200, 503))
        if not result.ok or result.data is None:
            return result

        ready = result.data.get("ready")
        components = result.data.get("components")
        if not isinstance(ready, bool) or not isinstance(components, dict):
            logger.warning("PMIS API /ready payload missing required fields")
            return ApiResult(
                ok=False,
                status_code=result.status_code,
                error_type="malformed_response",
                error_message="Readiness response is missing required fields.",
            )

        return result


def get_health(client: Optional[PMISApiClient] = None) -> ApiResult:
    """Convenience wrapper calling PMISApiClient.get_health()."""
    api = client if client is not None else PMISApiClient()
    return api.get_health()


def get_readiness(client: Optional[PMISApiClient] = None) -> ApiResult:
    """Convenience wrapper calling PMISApiClient.get_readiness()."""
    api = client if client is not None else PMISApiClient()
    return api.get_readiness()
