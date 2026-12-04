"""How the commit-evidence hook reads the per-layer TDD split, where
tdd-red-verifier captures RED and makes the RED commit, and
tdd-coder then captures GREEN and makes the GREEN commit.

The hook reads only the committing agent's own transcript, so it
cannot see the stamp the verifier's capture printed. A tdd-coder
RED entry with no stamp of its own is trusted only through a RED
commit on HEAD's first-parent history whose message pins, as a
`RED output: <log>` line followed by a `RED sha256: <digest>`
line, the sha256 that RED entry recorded. The raw log itself is
never re-hashed for this, because a log and an entry rewritten
together would match each other.

Only tdd-red-verifier may write a `RED sha256:` line, so the hook
denies any other gated agent's call that does. The GREEN capture
must launch after both the RED entry's header time and the RED
commit's committer date, since either one alone is set by a
single party.

The hook still cannot read the verifier's transcript, so it
cannot prove the verifier's capture printed that RED entry: it
trusts the verifier's pin, the RED entry's header and the
committer date the verifier's commit carries.
"""

import errno
import os
import re
import stat
from collections.abc import Callable
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import NamedTuple

RED_VERIFIER_AGENT_TYPE = "tdd-red-verifier"
LABEL_OPTION = "--label"
END_OF_OPTIONS = "--"
RUN_LABEL = re.compile(r"[A-Za-z0-9._-]+")
RED_DIGEST_PREFIX = "RED sha256: "
# git joins -m paragraphs with a blank line, so the two lines may
# share one paragraph or sit in consecutive ones.
RED_PROOF_LINES = re.compile(r"^RED output: (\S+)\n\n?RED sha256: ([0-9a-f]{64})$", re.MULTILINE)
RED_DIGEST_LINE_GREP = f"--grep=^{RED_DIGEST_PREFIX}"
# Each commit prints as <separator><committer epoch>, its message,
# a NUL, then the paths --name-only lists.
COMMIT_SEPARATOR = "\x1e"
MESSAGE_END = "\x00"
RED_COMMIT_FORMAT = "--format=%x1e%ct%n%B%x00"
# The capture script's documented log paths sit in a scratchpad
# under /tmp, never in the repo whose tree the agent edits.
RAW_LOG_ROOT = Path("/tmp")
RAW_LOG_SIZE_CAP_BYTES = 16 * 1024 * 1024
READ_CHUNK_BYTES = 1024 * 1024


class RedEntry(NamedTuple):
    text: str
    log_digest: str
    finished_at: datetime


class RedCommit(NamedTuple):
    committed_at: datetime
    message: str
    paths: list[str]


class RedVouch(NamedTuple):
    log_path: str
    # The later of the RED entry's header time and its RED
    # commit's committer date, which its committer can set.
    red_finished_at: datetime


def get_capture_label(words: list[str]) -> str | None:
    # tdd-red-verifier holds no Write tool, so its capture
    # call's own --label is the only place it names its run.
    options = words[1 : words.index(END_OF_OPTIONS)] if END_OF_OPTIONS in words else words[1:]
    labels = [
        option.removeprefix(f"{LABEL_OPTION}=") if option.startswith(f"{LABEL_OPTION}=") else value
        for option, value in zip(options, [*options[1:], None])
        if option == LABEL_OPTION or option.startswith(f"{LABEL_OPTION}=")
    ]
    label = labels[-1] if labels else None
    return label if label is not None and RUN_LABEL.fullmatch(label) else None


def get_red_commits(log_text: str) -> list[RedCommit]:
    # Parses `git log --name-only RED_COMMIT_FORMAT` output; a
    # record that does not parse is left out, so it vouches for
    # nothing.
    commits = []
    for record in log_text.split(COMMIT_SEPARATOR)[1:]:
        epoch, _, rest = record.partition("\n")
        message, has_end, names = rest.partition(MESSAGE_END)
        if not epoch.isdigit() or not has_end:
            continue
        committed_at = datetime.fromtimestamp(int(epoch), tz=timezone.utc)
        paths = [line for line in names.splitlines() if line]
        commits.append(RedCommit(committed_at, message, paths))
    return commits


def is_raw_log_path(log_path: str, repo: Path) -> bool:
    # The parent dir is resolved, the file name is not, so a
    # symlinked log still fails when its raw output is read.
    path = Path(log_path)
    if not path.is_absolute():
        return False
    parent = Path(os.path.realpath(path.parent))
    is_in_tmp = parent.is_relative_to(os.path.realpath(RAW_LOG_ROOT))
    return is_in_tmp and not parent.is_relative_to(repo.resolve())


def get_vouched_red_logs(
    *,
    red_entries: list[RedEntry],
    red_commits: list[RedCommit],
    is_test_path: Callable[[str], bool],
    repo: Path,
    clock_slack: timedelta,
) -> dict[str, RedVouch]:
    # Maps each RED entry's text to the log the RED commit that
    # pinned the sha256 the entry recorded names, and to when
    # that RED run finished. That commit must hold a test file
    # and land after the run; an entry no such commit pins is
    # left out.
    vouches = {}
    for commit in red_commits:
        if not any(is_test_path(path) for path in commit.paths):
            continue
        pinned_digests = {
            digest: log_path
            for log_path, digest in RED_PROOF_LINES.findall(commit.message)
            if is_raw_log_path(log_path, repo)
        }
        for entry in red_entries:
            is_after_run = commit.committed_at >= entry.finished_at - clock_slack
            if entry.log_digest in pinned_digests and is_after_run:
                red_finished_at = max(commit.committed_at, entry.finished_at)
                vouches.setdefault(entry.text, RedVouch(pinned_digests[entry.log_digest], red_finished_at))
    return vouches


def names_red_digest_line(texts: list[str]) -> bool:
    return any(RED_DIGEST_PREFIX.rstrip() in text for text in texts)


def get_unpinned_digest_lines(command: str, log_digests: list[str]) -> list[str]:
    # The verifier's RED commit message must carry every sha256
    # its RED entries recorded, since the GREEN step trusts those
    # entries only through that committed text.
    pinned_lines = [f"{RED_DIGEST_PREFIX}{digest}" for digest in log_digests]
    return [line for line in pinned_lines if line not in command]


def is_launched_after(launched_at: object, moment: datetime) -> bool:
    # A transcript timestamp that does not parse reads as not
    # after, so the order check fails closed.
    try:
        launched = datetime.fromisoformat(str(launched_at).replace("Z", "+00:00"))
    except ValueError:
        return False
    return launched.tzinfo is not None and launched > moment


def read_regular_file(path: Path) -> tuple[bytes, float]:
    # Returns the bytes and mtime of a regular file, reading at
    # most RAW_LOG_SIZE_CAP_BYTES. A symlink, a FIFO, a device or
    # a larger file raises OSError, which the caller reports as
    # unreadable.
    descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    try:
        status = os.fstat(descriptor)
        if not stat.S_ISREG(status.st_mode):
            raise OSError(errno.EINVAL, "not a regular file", str(path))
        chunks = []
        size = 0
        while chunk := os.read(descriptor, READ_CHUNK_BYTES):
            size += len(chunk)
            if size > RAW_LOG_SIZE_CAP_BYTES:
                raise OSError(errno.EFBIG, f"larger than {RAW_LOG_SIZE_CAP_BYTES} bytes", str(path))
            chunks.append(chunk)
        return b"".join(chunks), status.st_mtime
    finally:
        os.close(descriptor)
