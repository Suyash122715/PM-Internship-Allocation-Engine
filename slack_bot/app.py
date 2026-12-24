
from slack_bolt import App
from slack_bolt.adapter.socket_mode import SocketModeHandler

from slack_bot.config import (
    SLACK_BOT_TOKEN,
    SLACK_APP_TOKEN
)

app = App(token=SLACK_BOT_TOKEN)


@app.event("app_mention")
def handle_mention(event, say):
    say(
        "Hello! I am PMIS Bot. "
        "Type /pmis help to get started."
    )


if __name__ == "__main__":
    print("Starting PMIS Slack Bot...")

    handler = SocketModeHandler(
        app,
        SLACK_APP_TOKEN
    )

    handler.start()
