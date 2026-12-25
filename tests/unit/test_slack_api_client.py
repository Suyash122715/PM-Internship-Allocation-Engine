"""Mocked unit tests for the PMIS Slack bot FastAPI read client."""

from __future__ import annotations

import httpx
import pytest

from slack_bot.api_client import DEFAULT_TIMEOUT, PMISApiClient
from slack_bot.commands import HELP_MESSAGE, get_command_response


def _make_client(handler, base_url: str = "http://localhost:8000") -> PMISApiClient:
    transport = httpx.MockTransport(handler)
    http_client = httpx.Client(transport=transport)
    return PMISApiClient(base_url=base_url, client=http_client)


def test_default_timeouts_are_finite():
    assert DEFAULT_TIMEOUT.connect is not None and DEFAULT_TIMEOUT.connect > 0
    assert DEFAULT_TIMEOUT.read is not None and DEFAULT_TIMEOUT.read > 0
    assert DEFAULT_TIMEOUT.write is not None and DEFAULT_TIMEOUT.write > 0
    assert DEFAULT_TIMEOUT.pool is not None and DEFAULT_TIMEOUT.pool > 0


@pytest.mark.parametrize("bad_url", ["", "   ", "ftp://localhost:8000", "localhost:8000"])
def test_invalid_base_url_rejected(bad_url):
    with pytest.raises(ValueError, match="http:// or https://"):
        PMISApiClient(base_url=bad_url)


def test_base_url_trailing_slash_stripped():
    client = _make_client(
        lambda req: httpx.Response(200, json={"status": "HEALTHY", "database_connected": True}),
        base_url="http://localhost:8000/",
    )
    assert client.base_url == "http://localhost:8000"


def test_get_health_success():
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.method == "GET"
        assert request.url.path == "/health"
        return httpx.Response(
            200,
            json={
                "status": "HEALTHY",
                "database_connected": True,
                "dialect": "postgresql",
                "timestamp": "2026-12-25T00:00:00+00:00",
                "version": "1.0.0",
            },
        )

    result = _make_client(handler).get_health()
    assert result.ok is True
    assert result.status_code == 200
    assert result.data is not None
    assert result.data["status"] == "HEALTHY"
    assert result.data["database_connected"] is True
    assert result.data["dialect"] == "postgresql"


def test_get_readiness_success_200():
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.method == "GET"
        assert request.url.path == "/ready"
        return httpx.Response(
            200,
            json={
                "ready": True,
                "version": "1.0.0",
                "components": {
                    "database": {"status": "UP", "dialect": "postgresql", "schema_ok": True, "missing_tables": []},
                    "outbox_queue": {"status": "UP", "pending_events": 0, "oldest_pending_seconds": None},
                },
            },
        )

    result = _make_client(handler).get_readiness()
    assert result.ok is True
    assert result.status_code == 200
    assert result.data is not None
    assert result.data["ready"] is True


def test_get_readiness_http_503_structured():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            503,
            json={
                "ready": False,
                "version": "1.0.0",
                "reason": "Database unavailable",
                "components": {
                    "database": {"status": "DOWN", "dialect": None, "schema_ok": False, "missing_tables": []},
                    "outbox_queue": {"status": "UNKNOWN", "pending_events": None, "oldest_pending_seconds": None},
                },
            },
        )

    result = _make_client(handler).get_readiness()
    assert result.ok is True
    assert result.status_code == 503
    assert result.data is not None
    assert result.data["ready"] is False
    assert result.data["reason"] == "Database unavailable"


def test_timeout_error():
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("timed out", request=request)

    client = _make_client(handler)
    health = client.get_health()
    assert health.ok is False
    assert health.error_type == "timeout"
    assert "timed out" in (health.error_message or "").lower()

    readiness = client.get_readiness()
    assert readiness.ok is False
    assert readiness.error_type == "timeout"


def test_connection_error():
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("refused", request=request)

    result = _make_client(handler).get_health()
    assert result.ok is False
    assert result.error_type == "connection_error"
    assert "connect" in (result.error_message or "").lower()


@pytest.mark.parametrize(
    "status_code, expected_fragment",
    [
        (401, "401"),
        (403, "403"),
        (500, "500"),
        (502, "502"),
    ],
)
def test_http_error_responses(status_code, expected_fragment):
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            status_code,
            json={"error": {"code": "ERR", "message": "Service failure", "status_code": status_code}},
        )

    result = _make_client(handler).get_health()
    assert result.ok is False
    assert result.status_code == status_code
    assert result.error_type == "http_error"
    assert expected_fragment in (result.error_message or "")


def test_http_500_on_readiness_is_error():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(500, text="Internal Server Error")

    result = _make_client(handler).get_readiness()
    assert result.ok is False
    assert result.status_code == 500
    assert result.error_type == "http_error"
    assert "500" in (result.error_message or "")


def test_invalid_json_response():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, text="not-valid-json", headers={"Content-Type": "application/json"})

    health = _make_client(handler).get_health()
    assert health.ok is False
    assert health.error_type == "invalid_json"

    readiness = _make_client(handler).get_readiness()
    assert readiness.ok is False
    assert readiness.error_type == "invalid_json"


@pytest.mark.parametrize(
    "payload",
    [
        ["not", "a", "dict"],
        {},
        {"status": "HEALTHY"},
        {"status": 123, "database_connected": True},
        {"status": "HEALTHY", "database_connected": "yes"},
    ],
)
def test_malformed_health_payload(payload):
    result = _make_client(lambda req: httpx.Response(200, json=payload)).get_health()
    assert result.ok is False
    assert result.error_type == "malformed_response"


@pytest.mark.parametrize(
    "payload",
    [
        ["not", "a", "dict"],
        {},
        {"ready": True},
        {"ready": "yes", "components": {}},
        {"ready": True, "components": []},
    ],
)
def test_malformed_readiness_payload(payload):
    result = _make_client(lambda req: httpx.Response(200, json=payload)).get_readiness()
    assert result.ok is False
    assert result.error_type == "malformed_response"


def test_command_status_healthy_and_ready():
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/health":
            return httpx.Response(
                200,
                json={"status": "HEALTHY", "database_connected": True, "dialect": "postgresql"},
            )
        return httpx.Response(
            200,
            json={
                "ready": True,
                "components": {
                    "database": {"schema_ok": True},
                    "outbox_queue": {"pending_events": 3},
                },
            },
        )

    response = get_command_response("status", api_client=_make_client(handler))
    assert "PMIS Bot is running." in response
    assert "HEALTHY" in response
    assert "connected (postgresql)" in response
    assert "READY" in response
    assert "Schema: ok" in response
    assert "Pending outbox events: 3" in response


def test_command_status_not_ready_503():
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/health":
            return httpx.Response(200, json={"status": "DEGRADED", "database_connected": False})
        return httpx.Response(
            503,
            json={
                "ready": False,
                "reason": "Database unavailable",
                "components": {"database": {"schema_ok": False}},
            },
        )

    response = get_command_response("status", api_client=_make_client(handler))
    assert "DEGRADED" in response
    assert "disconnected" in response
    assert "NOT READY" in response
    assert "Database unavailable" in response


def test_command_status_backend_unreachable():
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("down", request=request)

    response = get_command_response("status", api_client=_make_client(handler))
    assert "PMIS Bot is running." in response
    assert "API Health: unavailable" in response
    assert "Readiness: unavailable" in response


def test_command_help_candidates_internships_allocate_unchanged():
    assert get_command_response("help") == HELP_MESSAGE
    assert "not available yet" in get_command_response("candidates").lower()
    assert "not available yet" in get_command_response("internships").lower()
    assert "No allocation was triggered" in get_command_response("allocate")
