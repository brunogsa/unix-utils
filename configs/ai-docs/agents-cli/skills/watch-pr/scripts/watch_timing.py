"""Timing for PR polling."""

from datetime import timedelta

POLL_MIN_AGE = timedelta(minutes=4)
WATCH_WINDOW = timedelta(hours=4)
