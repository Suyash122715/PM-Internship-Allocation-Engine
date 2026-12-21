
import os
from pathlib import Path
from dotenv import load_dotenv

# Locate the PMIS root directory
BASE_DIR = Path(__file__).resolve().parent.parent

# Explicitly load the root .env file
ENV_FILE = BASE_DIR / ".env"
load_dotenv(dotenv_path=ENV_FILE, override=True)

SLACK_BOT_TOKEN = os.getenv("SLACK_BOT_TOKEN")
SLACK_APP_TOKEN = os.getenv("SLACK_APP_TOKEN")

PMIS_API_URL = os.getenv(
    "PMIS_API_URL",
    "http://localhost:8000"
)

if not SLACK_BOT_TOKEN or not SLACK_APP_TOKEN:
    raise ValueError(
        f"Slack tokens missing. Check environment file: {ENV_FILE}"
    )

print("PMIS environment loaded successfully!")
