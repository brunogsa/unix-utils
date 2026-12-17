"""How the commit-evidence hook reads the per-layer TDD split,
where tdd-red-verifier captures RED and makes the RED commit,
and tdd-green-coder then captures GREEN and makes the GREEN commit.

The hook reads only the committing agent's own transcript, so it
cannot see the stamp the verifier's capture printed. A tdd-green-coder
RED entry with no stamp of its own is trusted only through a RED
commit on HEAD's first-parent history whose message pins, as a
`RED output: <log>` line followed by a `RED sha256: <digest>`
line, the sha256 that RED entry recorded. The raw log itself is
never re-hashed for this, because a log and an entry rewritten
together would match each other.

Any agent can write such lines into a message, through -m, -F,
-t, -C or an editor, so a pin vouches only when the hook's own
pin store holds its sha256 and log path. The hook appends a pin
there only when it lets through a tdd-red-verifier call whose
evidence passes, and only for a RED entry that verifier's own
capture stamped. A missing, unreadable, symlinked or
group/other-accessible store vouches for nothing. The GREEN
capture must launch after both the RED entry's header time and
the RED commit's committer date, since either one alone is set
by a single party.

The hook cannot read the verifier's transcript at GREEN time, so
it trusts a verifier-run commit as the verifier's: a stored pin,
the RED entry's header and the committer date the verifier's
commit carries. The store sits outside every repo tree.

The store screen denies a gated call whose literal text names
the store directory's leaf name in any letter case, and a file
edit whose path, as given or resolved, does. Limits:
- a name built at run time, as by variable concatenation, still
  passes, as does a script whose text names the store
- any process running as this user outside the hooked tools
  still writes the store
- only an HMAC key the agents cannot read, or a store owned by
  another OS user, closes these, which is left to the user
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

# git joins -m paragraphs with a blank line, so the two lines
# may share one paragraph or sit in consecutive ones.
RED_PROOF_LINES = re.compile(r"^RED output: (\S+)\n\n?RED sha256: ([0-9a-f]{64})$", re.MULTILINE)
RED_DIGEST_LINE_GREP = f"--grep=^{RED_DIGEST_PREFIX}"

# Each commit prints as <separator><committer epoch>, its
# message, a NUL, then the paths --name-only lists.
COMMIT_SEPARATOR = "\x1e"
MESSAGE_END = "\x00"
RED_COMMIT_FORMAT = "--format=%x1e%ct%n%B%x00"

# The capture script's documented log paths sit in a scratchpad
# under /tmp, never in the repo whose tree the agent edits.
RAW_LOG_ROOT = Path("/tmp")
RAW_LOG_SIZE_CAP_BYTES = 16 * 1024 * 1024
READ_CHUNK_BYTES = 1024 * 1024
RED_PIN_DIR_ENV = "AGENT_CLI_TDD_RED_PIN_DIR"
DEFAULT_RED_PIN_DIR = "/tmp/agent-cli/tdd-red-pins"
RED_PIN_STORE_NAME = "red-pins.txt"
OWNER_ONLY_DIR_MODE = 0o700
OWNER_ONLY_FILE_MODE = 0o600
GROUP_AND_OTHER_BITS = 0o077
RED_PIN_LINE = re.compile(r"([0-9a-f]{64})\t(\S+)")
SIBLING_DIRECTORY_NAME_CHARACTER = r"[A-Za-z0-9._-]"
RED_PIN_STORE_PROBLEM = (
    f"this call names the RED pin store directory or {RED_PIN_DIR_ENV}, and only this hook writes the "
    "RED pin store, from its own process, so no agent call may name it"
)
RED_PIN_STORE_WRITE_PROBLEM = (
    "this call writes a path inside the RED pin store directory, or one this hook cannot read, and only this "
    "hook writes the RED pin store, from its own process, so no agent call may write there"
)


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
    is_trusted_pin: Callable[[str, str], bool],
    clock_slack: timedelta,
) -> dict[str, RedVouch]:
    # Maps each RED entry's text to the log the RED commit that
    # pinned the sha256 the entry recorded names, and to when
    # that RED run finished.
    #
    # That commit must hold a test file and land after the run;
    # an entry no such commit pins is left out.
    vouches = {}
    for commit in red_commits:
        if not any(is_test_path(path) for path in commit.paths):
            continue
        pinned_digests = {
            digest: log_path
            for log_path, digest in RED_PROOF_LINES.findall(commit.message)
            if is_trusted_pin(digest, log_path)
        }
        for entry in red_entries:
            is_after_run = commit.committed_at >= entry.finished_at - clock_slack
            if entry.log_digest in pinned_digests and is_after_run:
                red_finished_at = max(commit.committed_at, entry.finished_at)
                vouches.setdefault(entry.text, RedVouch(pinned_digests[entry.log_digest], red_finished_at))
    return vouches


def get_unpinned_digest_lines(command: str, log_digests: list[str]) -> list[str]:
    # The verifier's RED commit message must carry every sha256
    # its RED entries recorded, since the GREEN step trusts
    # those entries only through that committed text.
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
    # most RAW_LOG_SIZE_CAP_BYTES.
    # A symlink, a FIFO, a device or a larger file raises
    # OSError, which the caller reports as unreadable.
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


def get_red_pin_dir() -> Path:
    return Path(os.environ.get(RED_PIN_DIR_ENV, DEFAULT_RED_PIN_DIR))


def names_red_pin_store(command: str) -> bool:
    if RED_PIN_DIR_ENV in command:
        return True

    # The leaf alone catches a path reached from the store's
    # parent, and macOS's default APFS volume ignores letter
    # case.
    pin_dir = os.path.normpath(get_red_pin_dir())
    leaf_names = sorted({os.path.basename(pin_dir), os.path.basename(os.path.realpath(pin_dir))})
    leaf_pattern = "|".join(re.escape(leaf_name) for leaf_name in leaf_names)
    store_leaf = re.compile(f"(?:{leaf_pattern})(?!{SIBLING_DIRECTORY_NAME_CHARACTER})", re.IGNORECASE)
    return store_leaf.search(command) is not None


def writes_red_pin_store(file_path: str, cwd: str | None) -> bool:
    joined_path = os.path.join(cwd or os.getcwd(), file_path)
    path_forms = [file_path, os.path.normpath(joined_path), os.path.realpath(joined_path)]
    return any(names_red_pin_store(path_form) for path_form in path_forms)


def open_owner_only_or_raise(path: str | Path, flags: int, *, kind: int, dir_fd: int | None = None) -> int:
    descriptor = os.open(path, flags | os.O_NOFOLLOW | os.O_NONBLOCK, OWNER_ONLY_FILE_MODE, dir_fd=dir_fd)
    status = os.fstat(descriptor)
    is_owner_only = status.st_uid == os.getuid() and not status.st_mode & GROUP_AND_OTHER_BITS
    if stat.S_IFMT(status.st_mode) != kind or not is_owner_only:
        os.close(descriptor)
        raise OSError(errno.EPERM, "not an owner-only file of the expected kind", str(path))
    return descriptor


def append_red_pins_or_raise(pins: list[tuple[str, str]]) -> None:
    pin_dir = get_red_pin_dir()
    pin_dir.parent.mkdir(mode=OWNER_ONLY_DIR_MODE, parents=True, exist_ok=True)
    try:
        pin_dir.mkdir(mode=OWNER_ONLY_DIR_MODE)
    except FileExistsError:
        pass
    dir_descriptor = open_owner_only_or_raise(pin_dir, os.O_RDONLY | os.O_DIRECTORY, kind=stat.S_IFDIR)
    try:
        flags = os.O_WRONLY | os.O_APPEND | os.O_CREAT
        descriptor = open_owner_only_or_raise(RED_PIN_STORE_NAME, flags, kind=stat.S_IFREG, dir_fd=dir_descriptor)
        try:
            os.write(descriptor, "".join(f"{digest}\t{log_path}\n" for digest, log_path in pins).encode())
        finally:
            os.close(descriptor)
    finally:
        os.close(dir_descriptor)


def read_trusted_red_pins_or_empty() -> frozenset[tuple[str, str]]:
    try:
        dir_descriptor = open_owner_only_or_raise(get_red_pin_dir(), os.O_RDONLY | os.O_DIRECTORY, kind=stat.S_IFDIR)
        try:
            descriptor = open_owner_only_or_raise(RED_PIN_STORE_NAME, os.O_RDONLY, kind=stat.S_IFREG, dir_fd=dir_descriptor)
        finally:
            os.close(dir_descriptor)
        try:
            text = os.read(descriptor, RAW_LOG_SIZE_CAP_BYTES).decode("utf-8", errors="replace")
        finally:
            os.close(descriptor)
    except OSError:
        return frozenset()
    matches = [RED_PIN_LINE.fullmatch(line) for line in text.splitlines()]
    return frozenset((match.group(1), match.group(2)) for match in matches if match is not None)
