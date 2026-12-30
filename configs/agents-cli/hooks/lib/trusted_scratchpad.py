"""Read session files back from a scratchpad in a shared /tmp.

Any local user can plant files there, so a dir or file that is a
symlink, not this user's, or group- or world-writable is skipped
rather than read. Each skip goes to the caller's
note_skipped(path, reason), so the hook printing it keeps its
own stderr prefix.
"""

import errno
import os
import re
import stat

NOTES_CAP_BYTES = 6000
SHARED_WRITE_BITS = stat.S_IWGRP | stat.S_IWOTH


def untrusted_reason(status):
    if status.st_uid != os.getuid():
        return f"owned by uid {status.st_uid}, not {os.getuid()}"
    if status.st_mode & SHARED_WRITE_BITS:
        return f"group- or world-writable ({stat.filemode(status.st_mode)})"
    return None


def open_trusted_dir(path, *, note_skipped):
    # The dir fd pins the checked dir, so a swap after the check
    # cannot redirect the file reads.
    try:
        fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    except FileNotFoundError:
        return None
    reason = untrusted_reason(os.fstat(fd))
    if reason is not None:
        os.close(fd)
        note_skipped(path, reason)
        return None
    return fd


def read_trusted_file(dir_fd, path, *, note_skipped):
    # O_NONBLOCK keeps a planted FIFO from hanging the session
    # start.
    try:
        fd = os.open(path.name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=dir_fd)
    except FileNotFoundError:
        return None
    except OSError as error:
        note_skipped(path, "a symlink" if error.errno == errno.ELOOP else error)
        return None
    with os.fdopen(fd, "rb") as file:
        status = os.fstat(file.fileno())
        reason = "not a regular file" if not stat.S_ISREG(status.st_mode) else untrusted_reason(status)
        if reason is not None:
            note_skipped(path, reason)
            return None
        return file.read()


def notes_section(path, notes):
    history = re.search(rb"^## History\b", notes, re.MULTILINE)
    if history:
        notes = notes[:history.start()]
    kept = notes[:NOTES_CAP_BYTES].decode("utf-8", errors="replace")
    section = f"Notes: {path}\n{kept}"
    if len(notes) > NOTES_CAP_BYTES:
        section += f"\n[notes cut at {NOTES_CAP_BYTES} of {len(notes)} bytes; read the rest in {path}]\n"
    return section
