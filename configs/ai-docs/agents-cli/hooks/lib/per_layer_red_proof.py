"""How the commit-evidence hook reads the per-layer TDD split, where
tdd-red-verifier captures RED and makes the RED commit, and
tdd-coder then captures GREEN and makes the GREEN commit.

The hook reads only the committing agent's own transcript, so it
cannot see the stamp the verifier's capture printed. A tdd-coder
RED entry with no stamp of its own is trusted only through a RED
commit in HEAD's history: its `RED output: <log>` line must name a
raw log whose sha256 equals the one that RED entry recorded.
"""

import re
from collections.abc import Callable

RED_VERIFIER_AGENT_TYPE = "tdd-red-verifier"
LABEL_OPTION = "--label"
END_OF_OPTIONS = "--"
RUN_LABEL = re.compile(r"[A-Za-z0-9._-]+")
RED_LOG_LINE = re.compile(r"^RED output: (\S+)$", re.MULTILINE)
RED_LOG_LINE_GREP = "--grep=^RED output: "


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


def get_named_red_logs(commit_messages: str) -> list[str]:
    return RED_LOG_LINE.findall(commit_messages)


def get_vouched_red_logs(
    *,
    recorded_digest_lines: dict[str, str],
    named_red_logs: list[str],
    get_log_digest_line: Callable[[str], str | None],
) -> dict[str, str]:
    # Maps each RED entry's text to the named raw log whose
    # sha256 matches the one that entry recorded; an entry no
    # named log matches is left out.
    log_digest_lines = {path: get_log_digest_line(path) for path in named_red_logs}
    return {
        entry: path
        for entry, recorded in recorded_digest_lines.items()
        for path, digest_line in log_digest_lines.items()
        if digest_line == recorded
    }
