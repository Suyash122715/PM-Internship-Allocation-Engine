import pytest
from unittest.mock import Mock

from slack_bot.commands import (
    HELP_MESSAGE,
    parse_command,
    get_command_response,
)


@pytest.mark.parametrize(
    "text, expected",
    [
        ("help", "help"),
        ("status", "status"),
        ("candidates", "candidates"),
        ("internships", "internships"),
        ("allocate", "allocate"),
        ("", "help"),
        ("   ", "help"),
        (None, "help"),
        ("   HELP   ", "help"),
        ("xyz", "xyz"),
        ("help extra", "unknown"),
    ],
)
def test_parse_command(text, expected):
    assert parse_command(text) == expected


def test_help_response():
    assert get_command_response("help") == HELP_MESSAGE


def test_empty_command_returns_help():
    assert get_command_response("") == HELP_MESSAGE


def test_status_response():
    import httpx
    from slack_bot.api_client import PMISApiClient

    called_paths = []

    def handler(request: httpx.Request) -> httpx.Response:
        called_paths.append(request.url.path)
        if request.url.path == "/health":
            return httpx.Response(
                200,
                json={"status": "HEALTHY", "database_connected": True, "dialect": "postgresql"},
            )
        if request.url.path == "/ready":
            return httpx.Response(
                200,
                json={
                    "ready": True,
                    "components": {
                        "database": {"schema_ok": True},
                        "outbox_queue": {"pending_events": 0},
                    },
                },
            )
        return httpx.Response(404)

    api_client = PMISApiClient(
        base_url="http://localhost:8000",
        client=httpx.Client(transport=httpx.MockTransport(handler)),
    )
    response = get_command_response("status", api_client=api_client)
    assert called_paths == ["/health", "/ready"]
    assert "PMIS Bot is running." in response
    assert "HEALTHY" in response
    assert "connected (postgresql)" in response
    assert "READY" in response
    assert "Schema: ok" in response


@pytest.mark.parametrize("command", ["candidates", "internships"])
def test_statistics_integration_pending(command):
    response = get_command_response(command)
    assert "pending" in response
    assert "not available" in response


def test_allocation_is_not_triggered():
    response = get_command_response("allocate")
    assert "pending" in response
    assert "No allocation was triggered" in response


def test_unknown_command():
    response = get_command_response("xyz")
    assert "Unknown command" in response
    assert "/pmis help" in response


def test_extra_arguments_are_rejected():
    response = get_command_response("help extra")
    assert "Unknown command" in response


def test_slash_handler_sends_ephemeral_response():
    import inspect
    from slack_bot.commands import handle_pmis_command

    params = list(inspect.signature(handle_pmis_command).parameters.keys())
    assert params == ["ack", "command", "respond"]
    assert "api_client" not in params

    ack = Mock()
    respond = Mock()

    result = handle_pmis_command(
        ack=ack,
        command={"text": "help"},
        respond=respond,
    )

    ack.assert_called_once_with()
    respond.assert_called_once()
    assert respond.call_args.kwargs["response_type"] == "ephemeral"
    assert "PMIS Bot Commands" in respond.call_args.kwargs["text"]
    assert result is None


def test_slash_handler_acks_before_backend_http_call():
    import httpx
    from slack_bot.api_client import PMISApiClient
    from slack_bot.commands import create_pmis_command_handler

    events = []

    def handler(request: httpx.Request) -> httpx.Response:
        events.append(f"http:{request.url.path}")
        if request.url.path == "/health":
            return httpx.Response(200, json={"status": "HEALTHY", "database_connected": True})
        return httpx.Response(200, json={"ready": True, "components": {}})

    api_client = PMISApiClient(
        base_url="http://localhost:8000",
        client=httpx.Client(transport=httpx.MockTransport(handler)),
    )
    ack = Mock(side_effect=lambda: events.append("ack"))
    respond = Mock(side_effect=lambda **kwargs: events.append("respond"))

    bolt_handler = create_pmis_command_handler(api_client=api_client)
    bolt_handler(ack=ack, command={"text": "status"}, respond=respond)

    ack.assert_called_once_with()
    respond.assert_called_once()
    assert events == ["ack", "http:/health", "http:/ready", "respond"]
    assert respond.call_args.kwargs["response_type"] == "ephemeral"
    assert "HEALTHY" in respond.call_args.kwargs["text"]
