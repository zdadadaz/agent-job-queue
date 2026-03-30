"""Configuration for the job queue system."""
import os

GATEWAY_URL = os.environ.get("OPENCLAW_GATEWAY_URL", "http://127.0.0.1:18789")
GATEWAY_TOKEN = os.environ.get("OPENCLAW_GATEWAY_TOKEN", "")

DB_PATH = os.path.expanduser("~/.openclaw/workspace/job_queue/job_queue.db")

# Agent configuration
AGENTS = {
    "main": {
        "session_key": "main",
        "dispatch_mode": "message",
        "slack_channel": "CUWQ5G801",
        "max_concurrent": 1,
    },
    "code-dev": {
        "session_key": "code-dev",
        "dispatch_mode": "message",
        "slack_channel": "CUWQ5G801",
        "max_concurrent": 1,
    },
    "learnyourway-viet": {
        "session_key": "learnyourway-viet",
        "dispatch_mode": "message",
        "slack_channel": "CUWQ5G801",
        "max_concurrent": 1,
    },
}

# Rate limit backoff schedule in seconds: 30m, 1h, 2h, 4h
BACKOFF_SCHEDULE = [1800, 3600, 7200, 14400]
MAX_CONSECUTIVE_FAILURES = 5

# Job timeout in seconds (2 hours)
JOB_TIMEOUT_SECONDS = 7200
