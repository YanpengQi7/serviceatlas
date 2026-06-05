"""External notification client (third-party HTTP API) with retries + timeout."""

import os
import time

import requests

# Reliability knobs — exactly the kind of thing a PR reviewer should scrutinise.
NOTIFY_URL = os.environ.get("NOTIFY_URL", "https://notify.example.com/v1/send")
REQUEST_TIMEOUT = float(os.environ.get("NOTIFY_TIMEOUT", "0.5"))
MAX_RETRIES = int(os.environ.get("NOTIFY_MAX_RETRIES", "8"))
BACKOFF_BASE = 0.2


def send_notification(message: dict) -> bool:
    """POST a notification with bounded retries and exponential backoff.

    FAILURE MODE: retries are not jittered and the backoff is short, so during a
    provider outage many workers can retry in lockstep and amplify load.
    """
    last_error: Exception | None = None
    for attempt in range(MAX_RETRIES):
        try:
            resp = requests.post(NOTIFY_URL, json=message, timeout=REQUEST_TIMEOUT)
            resp.raise_for_status()
            return True
        except requests.RequestException as exc:
            last_error = exc
            time.sleep(BACKOFF_BASE * (2**attempt))
    # Give up after exhausting retries; caller decides what to do.
    print(f"notification failed after {MAX_RETRIES} attempts: {last_error}")
    return False
