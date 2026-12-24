"""Slash command parsing and responses for the PMIS Slack bot."""


HELP_MESSAGE = (
    "*PMIS Bot Commands*\n"
    "`/pmis help` - Show available commands.\n"
    "`/pmis status` - Show bot status.\n"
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


def get_command_response(text):
    """Return the response for a PMIS slash command."""
    command = parse_command(text)

    if command == "help":
        return HELP_MESSAGE

    if command == "status":
        return (
            "PMIS Bot is running. "
            "Backend health integration is pending."
        )

    if command == "candidates":
        return (
            "Candidate statistics integration is pending. "
            "Live candidate data is not available yet."
        )

    if command == "internships":
        return (
            "Internship statistics integration is pending. "
            "Live internship data is not available yet."
        )

    if command == "allocate":
        return (
            "Allocation integration is pending. "
            "No allocation was triggered."
        )

    return (
        "Unknown command. Use `/pmis help` to see available commands."
    )

def handle_pmis_command(ack, command):
    ack()

    response = get_command_response(
        command.get("text", "")
    )

    return {
        "response_type": "ephemeral",
        "text": response,
    }