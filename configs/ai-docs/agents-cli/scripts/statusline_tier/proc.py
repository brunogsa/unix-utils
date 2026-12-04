"""Child processes and scans bounded by a timeout, so a hung
Keychain prompt or a slow catalog read can never hold the
statusline past its budget."""

import os
import re
import signal
import subprocess
import time

TIMEOUT_EXIT = 128 + signal.SIGTERM
COMMAND_NOT_FOUND = 127
DEFAULT_TIMEOUT_SECS = 3.0
SECONDS_TEXT = re.compile(r"(?:\d+\.?\d*|\.\d+)\Z")


class TimedOut(Exception):
    """A scan outlived its deadline."""


def timeout_secs(env, name):
    """An unset or empty variable is the default; text `sleep` would
    reject means no wait at all, as the shell watchdog did."""
    text = env.get(name, "")
    if text == "":
        return DEFAULT_TIMEOUT_SECS
    return float(text) if SECONDS_TEXT.match(text) else 0.0


class Deadline:
    """A point in time a cooperative scan checks against."""

    def __init__(self, secs, clock=time.monotonic):
        self._clock = clock
        self._expires_at = clock() + secs

    def remaining(self):
        return max(0.0, self._expires_at - self._clock())

    def check(self):
        if self._clock() >= self._expires_at:
            raise TimedOut()


def _exit_status(returncode):
    """A signal death reads as the shell's 128+N exit status."""
    return 128 - returncode if returncode < 0 else returncode


def _terminate_group(pid):
    try:
        os.killpg(pid, signal.SIGTERM)
    except ProcessLookupError:
        try:
            os.kill(pid, signal.SIGTERM)
        except ProcessLookupError:
            pass


def run_with_timeout(argv, timeout, env, merge_stderr=False):
    """Run argv with stdin from /dev/null in its own process group
    and return (exit status, stdout bytes).

    On timeout the whole group gets SIGTERM, so a grandchild cannot
    keep the stdout pipe open past the budget."""
    stderr = subprocess.STDOUT if merge_stderr else subprocess.DEVNULL
    try:
        child = subprocess.Popen(
            argv, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=stderr,
            env=dict(env), start_new_session=True,
        )
    except OSError:
        return COMMAND_NOT_FOUND, b""
    try:
        out, _ = child.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        _terminate_group(child.pid)
        out, _ = child.communicate()
    return _exit_status(child.returncode), out
