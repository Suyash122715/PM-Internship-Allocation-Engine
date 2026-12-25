"""Slash command parsing and responses for the PMIS Slack bot."""

from slack_bot.api_client import get_health, get_readiness


HELP_MESSAGE = (
    "*PMIS Bot Commands*\n"
    "`/pmis help` - Show available commands.\n"
    "`/pmis status` - Show bot and backend status.\n"
    "`/pmis candidates` - Show candidate information.\n"
    "`/pmis internships` - Show internship information.\n"
    "`/pmis allocate` - Request internship allocation."
)


def parse_command(text):
    """Extract the subcommand from Slack command text."""
    parts = (text or "").strip().lower().split()

    if not parts:
        return "help"

    if len(parts) != 1:
        return "unknown"

    return parts[0]


def format_status_response(api_client=None):
    """Fetch live FastAPI health and readiness and format a Slack status message."""
    lines = ["*PMIS Status*", "PMIS Bot is running."]

    try:
        health = get_health(api_client)
        readiness = get_readiness(api_client)
    except ValueError:
        lines.append("API configuration error: check `PMIS_API_URL`.")
        return "\n".join(lines)

    if health.ok and health.data is not None:
        api_status = health.data.get("status", "UNKNOWN")
        db_connected = health.data.get("database_connected")
        dialect = health.data.get("dialect")
        db_label = "connected" if db_connected else "disconnected"
        dialect_suffix = f" ({dialect})" if isinstance(dialect, str) and dialect else ""
        lines.append(f"API Health: `{api_status}` | Database: {db_label}{dialect_suffix}")
    else:
        lines.append(f"API Health: unavailable ({health.error_message or 'unknown error'})")

    if readiness.ok and readiness.data is not None:
        is_ready = readiness.data.get("ready") is True
        ready_label = "READY" if is_ready else "NOT READY"
        components = readiness.data.get("components") or {}
        db_comp = components.get("database") if isinstance(components, dict) else None
        outbox_comp = components.get("outbox_queue") if isinstance(components, dict) else None

        details = []
        if isinstance(db_comp, dict) and "schema_ok" in db_comp:
            schema_label = "ok" if db_comp.get("schema_ok") else "missing tables"
            details.append(f"Schema: {schema_label}")
        if isinstance(outbox_comp, dict) and outbox_comp.get("pending_events") is not None:
            details.append(f"Pending outbox events: {outbox_comp.get('pending_events')}")

        detail_suffix = f" | {' | '.join(details)}" if details else ""
        lines.append(f"Readiness: `{ready_label}`{detail_suffix}")

        reason = readiness.data.get("reason")
        if not is_ready and isinstance(reason, str) and reason.strip():
            lines.append(f"Reason: {reason.strip()}")
    else:
        lines.append(f"Readiness: unavailable ({readiness.error_message or 'unknown error'})")

    return "\n".join(lines)


def get_command_response(text, api_client=None):
    """Return the response for a PMIS slash command."""
    command = parse_command(text)

    if command == "help":
        return HELP_MESSAGE

    if command == "status":
        return format_status_response(api_client=api_client)

    if command == "candidates":
        return (
            "Global candidate statistics are not available yet. "
            "Backend aggregate endpoint integration is pending."
        )

    if command == "internships":
        return (
            "Global internship statistics are not available yet. "
            "Backend aggregate endpoint integration is pending."
        )

    if command == "allocate":
        return (
            "Allocation integration is pending. "
            "No allocation was triggered."
        )

    return (
        "Unknown command. Use `/pmis help` to see available commands."
    )


def create_pmis_command_handler(api_client=None):
    """Create a Slack Bolt /pmis handler with only supported Bolt arguments."""

    def _handle_pmis_command(ack, command, respond):
        ack()
        response = get_command_response(
            command.get("text", ""),
            api_client=api_client,
        )
        respond(
            response_type="ephemeral",
            text=response,
        )

    return _handle_pmis_command


handle_pmis_command = create_pmis_command_handler()
