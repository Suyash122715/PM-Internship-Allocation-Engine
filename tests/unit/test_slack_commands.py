import pytest
from unittest.mock import Mock, call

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
    response = get_command_response("status")
    assert "running" in response
    assert "pending" in response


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
    from slack_bot.commands import handle_pmis_command

    ack = Mock()

    result = handle_pmis_command(
        ack=ack,
        command={"text": "help"},
    )

    ack.assert_called_once()

    assert ack.call_args.kwargs["response_type"] == "ephemeral"
    assert "PMIS Bot Commands" in ack.call_args.kwargs["text"]
    assert result is None