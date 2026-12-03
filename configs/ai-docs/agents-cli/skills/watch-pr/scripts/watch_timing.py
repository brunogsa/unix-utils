"""Timing shared by PR polling and watch locks."""

from datetime import timedelta

POLL_MIN_AGE = timedelta(minutes=4)
WATCH_WINDOW = timedelta(hours=4)
