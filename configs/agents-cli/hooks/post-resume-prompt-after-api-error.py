#!/usr/bin/env python3
# post-resume-prompt-after-api-error - Re-prompt the session
# after a transient API error kills a turn, so an unattended
# loop keeps running.
#
# Usage (StopFailure hook, then Stop hook):
#   python3 post-resume-prompt-after-api-error.py
#   python3 post-resume-prompt-after-api-error.py --reset
#
# Usage (internal, run by tmux after the backoff delay):
#   post-resume-prompt-after-api-error.py --send <pane-id>
#     <attempt> <session-key> <token>
#
# Why this exists:
#   When the API drops the stream after Claude emitted content,
#   Claude Code finalizes the partial turn instead of retrying,
#   since emitted tokens cannot be un-emitted.
#
#   Verified in the 2.1.226 binary: no retry env var reaches
#   that path.
#
#   StopFailure's output and exit code are ignored, so the hook
#   can only act through side effects. Under tmux, the side
#   effect that restarts a turn is typing into its own pane.
#
# Why only transient errors resume:
#   Resuming into a rate limit or an over-long prompt cannot
#   succeed, and an unrecognized kind is likelier another
#   unrecoverable one.
#
# Why subagent failures are skipped:
#   StopFailure also fires for a subagent, with agent_id set,
#   while the main turn is still alive and retries the task.
#
#   Observed in session 9f787938: the subagent died at 18:05:51
#   and the parent retried at 18:06:31.

import fcntl
import hashlib
import json
import os
import re
import secrets
import shlex
import stat
import subprocess
import sys
import tempfile
import time
from contextlib import contextmanager
from pathlib import Path
from typing import NamedTuple

HOOK_NAME = "post-resume-prompt-after-api-error"
SCRIPT_PATH = Path(__file__).resolve()

# One rung per allowed resume, so the ladder's length is the
# budget.
BACKOFF_SECONDS = (15, 60, 180)
MAX_RESUMES = len(BACKOFF_SECONDS)

RESUME_KINDS = frozenset({"server_error", "timeout", "overloaded_error", "Overloaded"})

# Claude Code's binary is named after its version (e.g.
# "2.1.226"), so no stable name can be allow-listed.
# A shell in the pane means Claude Code exited, and typed text
# would run as a command.
SHELL_COMMANDS = frozenset({"bash", "zsh", "sh", "fish", "dash", "ksh"})

# Sending text and Enter in one burst was observed to drop the
# newline into the composer as a literal.
SUBMIT_PAUSE_SECONDS = 0.3

STATE_DIR_NAME = ".claude-stopfailure-resume"
PRIVATE_DIR_MODE = 0o700
SHARED_WRITE_BITS = stat.S_IWGRP | stat.S_IWOTH
TOKEN_BYTES = 16

PANE_PATTERN = re.compile(r"%[0-9]+")
ATTEMPT_PATTERN = re.compile(r"[1-9][0-9]*")
COUNT_PATTERN = re.compile(r"0|[1-9][0-9]*")
SESSION_KEY_PATTERN = re.compile(r"[a-f0-9]{64}")
TOKEN_PATTERN = re.compile(r"[a-f0-9]{32}")


class SessionState(NamedTuple):
    directory: str
    file: str
    key: str


def print_help():
    print(f"""{HOOK_NAME}.py - Re-prompt a tmux session after a transient API error

Usage:
  {HOOK_NAME}.py                 (Claude Code StopFailure hook)
  {HOOK_NAME}.py --reset         (Claude Code Stop hook)
  {HOOK_NAME}.py --send <pane-id> <attempt> <session-key> <token>

stdin: the hook event JSON, with session_id, and error, error_details
  or transcript_path to classify the failure
state: ~/{STATE_DIR_NAME}/<sha256 of the JSON session id>.count
stderr: why a retry reservation or its tmux schedule failed
exit: 0 always, so no outcome blocks the session""")


def resume_message(attempt):
    # Must not start with "/" or "!", which the Claude Code TUI
    # reads as a slash command or a shell command.
    return (
        f"[auto-resume {attempt}/{MAX_RESUMES}] The auto-resume hook sent this prompt after a transient"
        " API error ended the previous turn. Re-ground from your /tmp scratchpad and the TaskList,"
        " then continue exactly where you left off."
    )


def is_owned_dir(path):
    status = os.lstat(path)
    return stat.S_ISDIR(status.st_mode) and status.st_uid == os.getuid()


def is_private_home(home):
    if not home.startswith("/") or home == "/":
        return False
    return is_owned_dir(home) and not os.lstat(home).st_mode & SHARED_WRITE_BITS


def private_state_dir():
    home = os.environ.get("HOME", "")
    if not is_private_home(home):
        return None
    directory = os.path.join(home, STATE_DIR_NAME)
    try:
        os.mkdir(directory, PRIVATE_DIR_MODE)
    except FileExistsError:
        pass
    is_private = is_owned_dir(directory) and stat.S_IMODE(os.lstat(directory).st_mode) == PRIVATE_DIR_MODE
    return directory if is_private else None


def state_for_key(key):
    directory = private_state_dir()
    if directory is None:
        return None
    return SessionState(directory, os.path.join(directory, f"{key}.count"), key)


def session_key(payload):
    session_id = payload.get("session_id")
    if not isinstance(session_id, str) or not session_id:
        return None
    encoded = json.dumps(session_id, ensure_ascii=False).encode("utf-8", "surrogatepass")
    return hashlib.sha256(encoded).hexdigest()


@contextmanager
def locked(state):
    descriptor = os.open(state.directory, os.O_RDONLY)
    try:
        fcntl.flock(descriptor, fcntl.LOCK_EX)
        yield
    finally:
        os.close(descriptor)


def read_reservation(state):
    """Return the stored reservation, or "" when absent.

    None when the file is not this account's regular file.
    """
    try:
        status = os.lstat(state.file)
    except FileNotFoundError:
        return ""
    if not stat.S_ISREG(status.st_mode) or status.st_uid != os.getuid():
        return None
    return Path(state.file).read_text(encoding="utf-8", errors="replace").rstrip("\n")


def replace_atomically(path, text):
    descriptor, temporary = tempfile.mkstemp(dir=os.path.dirname(path), prefix=".reservation.")
    try:
        with os.fdopen(descriptor, "wb", buffering=0) as stream:
            stream.write(text.encode())
        os.replace(temporary, path)
    except OSError:
        os.unlink(temporary)
        raise


def write_reservation(state, reservation):
    try:
        replace_atomically(state.file, f"{reservation}\n")
    except OSError as error:
        print(f"{HOOK_NAME}: could not persist the retry reservation: {error}", file=sys.stderr)
        return False
    return True


def next_attempt(previous_reservation):
    previous_count = previous_reservation.split(" ", 1)[0] or "0"
    if not COUNT_PATTERN.fullmatch(previous_count) or len(previous_count) > len(str(MAX_RESUMES)):
        return None
    attempt = int(previous_count) + 1
    return attempt if attempt <= MAX_RESUMES else None


def nonempty_string(value):
    return value if isinstance(value, str) and value else None


def event_error_kind(payload):
    details = payload.get("error_details")
    nested_kind = details.get("error") if isinstance(details, dict) else None
    return nonempty_string(payload.get("error")) or nonempty_string(nested_kind)


def api_error_kind(line):
    try:
        entry = json.loads(line)
    except ValueError:
        return None
    if not isinstance(entry, dict) or entry.get("isApiErrorMessage") is not True:
        return None
    return nonempty_string(entry.get("error"))


def transcript_error_kind(transcript_path):
    if not isinstance(transcript_path, str) or not os.path.isfile(transcript_path):
        return None
    newest_kind = None
    with open(transcript_path, encoding="utf-8", errors="replace") as transcript:
        for line in transcript:
            newest_kind = api_error_kind(line) or newest_kind
    return newest_kind


def is_resumable_failure(payload):
    # An explicit current kind wins, so an older transcript
    # error cannot override the failure that just happened.
    kind = event_error_kind(payload) or transcript_error_kind(payload.get("transcript_path"))
    return kind in RESUME_KINDS


def is_main_session_in_tmux(payload):
    has_pane = bool(os.environ.get("TMUX")) and PANE_PATTERN.fullmatch(os.environ.get("TMUX_PANE", ""))
    return bool(has_pane) and payload.get("agent_id") in (None, False, "")


def tmux_succeeds(arguments):
    try:
        completed = subprocess.run(["tmux", *arguments], stdin=subprocess.DEVNULL, check=False)
    except OSError:
        return False
    return completed.returncode == 0


def request_delayed_send(pane, attempt, state, token):
    delayed_command = shlex.join([sys.executable, str(SCRIPT_PATH), "--send", pane, str(attempt), state.key, token])
    delay = BACKOFF_SECONDS[attempt - 1]

    # The tmux server owns a `run-shell -b -d` job, so the
    # job outlives the hook, which is reaped on its timeout
    # before the longest backoff.
    return tmux_succeeds(["run-shell", "-b", "-d", str(delay), delayed_command])


def reserve_next_attempt(state):
    """Return (previous, new reservation, attempt, token).

    None when no retry is due or the reservation was not stored.
    """
    with locked(state):
        previous_reservation = read_reservation(state)
        if previous_reservation is None:
            return None
        attempt = next_attempt(previous_reservation)
        if attempt is None:
            return None
        token = secrets.token_hex(TOKEN_BYTES)
        reservation = f"{attempt} {token}"
        if not write_reservation(state, reservation):
            return None
    return previous_reservation, reservation, attempt, token


def restore_after_rejection(state, previous_reservation, rejected_reservation):
    with locked(state):
        if read_reservation(state) != rejected_reservation:
            return
        if previous_reservation:
            write_reservation(state, previous_reservation)
        else:
            os.unlink(state.file)


def schedule_resume(payload, pane):
    key = session_key(payload)
    state = state_for_key(key) if key else None
    reserved = state and reserve_next_attempt(state)
    if not reserved:
        return
    previous_reservation, reservation, attempt, token = reserved
    if request_delayed_send(pane, attempt, state, token):
        return
    print(f"{HOOK_NAME}: tmux rejected retry scheduling for pane {pane}", file=sys.stderr)
    restore_after_rejection(state, previous_reservation, reservation)


def reset_budget(payload):
    key = session_key(payload)
    state = state_for_key(key) if key else None
    if state is None:
        return
    with locked(state):
        if not os.path.islink(state.file):
            Path(state.file).unlink(missing_ok=True)


def is_valid_send(pane, attempt, key, token):
    return bool(
        PANE_PATTERN.fullmatch(pane)
        and ATTEMPT_PATTERN.fullmatch(attempt)
        and SESSION_KEY_PATTERN.fullmatch(key)
        and TOKEN_PATTERN.fullmatch(token)
    )


def consume_reservation(state, attempt, token):
    """Return whether the pending reservation matched this job.

    Consuming it keeps only the attempt count.
    """
    with locked(state):
        if read_reservation(state) != f"{attempt} {token}":
            return False
        return write_reservation(state, attempt)


def pane_command(pane):
    try:
        completed = subprocess.run(
            ["tmux", "display-message", "-t", pane, "-p", "#{pane_current_command}"],
            stdin=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            text=True,
            check=False,
        )
    except OSError:
        return None
    return completed.stdout.rstrip("\n") if completed.returncode == 0 else None


def type_resume_prompt(pane, attempt):
    command = pane_command(pane)
    if command is None or command in SHELL_COMMANDS:
        return
    if not tmux_succeeds(["send-keys", "-t", pane, "-l", resume_message(attempt)]):
        return
    time.sleep(SUBMIT_PAUSE_SECONDS)
    tmux_succeeds(["send-keys", "-t", pane, "Enter"])


def send_resume(arguments):
    pane, attempt, key, token = (list(arguments) + [""] * 4)[:4]
    if not is_valid_send(pane, attempt, key, token):
        return
    state = state_for_key(key)
    if state is None or not consume_reservation(state, attempt, token):
        return
    type_resume_prompt(pane, int(attempt))


def read_payload():
    if sys.stdin.isatty():
        return None
    try:
        payload = json.loads(sys.stdin.read())
    except ValueError:
        return None
    return payload if isinstance(payload, dict) else None


def run(arguments):
    mode = arguments[0] if arguments else None
    if mode == "--send":
        send_resume(arguments[1:])
        return
    payload = read_payload()
    if payload is None:
        return
    if mode == "--reset":
        reset_budget(payload)
    elif is_main_session_in_tmux(payload) and is_resumable_failure(payload):
        schedule_resume(payload, os.environ["TMUX_PANE"])


def main(arguments):
    if arguments == ["--help"]:
        print_help()
        return 0
    try:
        run(arguments)
    except OSError as error:
        print(f"{HOOK_NAME}: skipped: {error}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
