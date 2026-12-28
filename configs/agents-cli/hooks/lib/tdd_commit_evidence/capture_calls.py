import re
import shlex
from collections.abc import Iterator
from pathlib import Path
from typing import NamedTuple

from .dependencies import HOOKS_DIR, vendor_adapter
from .git_reads import is_committed_unchanged
from .shell_words import END_OF_OPTIONS, SHELL_OPERATOR

# The script is trusted at the install path tdd-green-coder.md
# names and beside this hook, since a worktree runs its own
# copy.
CAPTURE_CALL = "~/.claude/scripts/capture-tdd-evidence.py"
CAPTURE_SCRIPTS = (HOOKS_DIR.parent / "scripts" / "capture-tdd-evidence.py", Path(CAPTURE_CALL).expanduser())
CAPTURE_GUIDANCE = (
    f"write each entry by running the test command through `{CAPTURE_CALL} --label <run-label> --kind RED "
    "-- '<command>'`, then `--kind GREEN`, as a Bash call of its own with nothing chained, piped or "
    "redirected after it, and leave the entry it appends unedited"
)
CODEX_CAPTURE_GUIDANCE = (
    ' In Codex, use `text(await tools.exec_command({cmd:"...",yield_time_ms:1000}));` for the capture. '
    'If it returns a process session ID, repeat `text(await tools.write_stdin({session_id:<id>,chars:"",'
    'yield_time_ms:1000}));` by itself until the capture exits and the stamp has printed. '
    'If Codex yields an outer cell ID, restart the evidence run with short polls.'
)
BACKGROUND_CAPTURE_NOTE = (
    f"a `{CAPTURE_CALL}` call in this run used run_in_background, whose result returns before the run "
    "ends, so its evidence-stamp line never reached this transcript; rerun that capture in the foreground, "
    "then "
)
CAPTURE_SCRIPT_NAME = Path(CAPTURE_CALL).name
CAPTURE_CHAIN_OPERATORS = {"|", "|&", "||", "&&", ";", ";;", "&"}
CAPTURE_COMMAND_STARTS = {*CAPTURE_CHAIN_OPERATORS, "(", "{"}
NEWLINE_AS_CHAIN_SEPARATOR = " ; "
CAPTURE_IN_PIPE_OR_CHAIN_PROBLEM = (
    f"this call runs {CAPTURE_SCRIPT_NAME} inside a pipe or a ;, &&, || or & chain, so the exit code and "
    "output you read belong to the pipe or chain, not to the test run, and the entry it appends would "
    f"block every commit on this run label; run {CAPTURE_SCRIPT_NAME} as a Bash call of its own, with "
    f"nothing piped or chained after it: `{CAPTURE_CALL} --label <run-label> --kind RED --log "
    "/absolute/red.txt -- '<command>'`. It already prints only the output tail, so it needs no "
    "`| tail`; read the full output from its --log file afterwards. A redirect such as `> file 2>&1` "
    "is not denied, but it hides the evidence-stamp line the commit check reads from this transcript"
)

PLAIN_WORD = r"(?:[A-Za-z0-9_./=:,@%+~-]|'[^'\n]*')+"
PLAIN_CAPTURE_CALL = re.compile(rf"(?:cd +{PLAIN_WORD} +&& +)?{PLAIN_WORD}(?: +{PLAIN_WORD})*")
CAPTURE_CALL_WORD = re.compile(rf"&&|{PLAIN_WORD}")
CAPTURE_FREE_TEXT_OPTIONS = ("--reason", "--note", "--expect")
CAPTURE_ATTACHED_FREE_TEXT_PREFIXES = tuple(f"{option}=" for option in CAPTURE_FREE_TEXT_OPTIONS)
HIDDEN_FREE_TEXT = "''"
STAMP_LINE = re.compile(r"^evidence-stamp: (NEVER-RED|RED|GREEN) ([0-9a-f]{64})$")

LOG_OPTION = "--log"
ATTACHED_LOG_PREFIX = "--log="


def can_run_other_code(command: str) -> bool:
    # Only plain words and single-quoted strings are read, since
    # bash expands $'', ${}, escapes and the like in ways shlex
    # does not, and any of them could print a stamp line.
    return PLAIN_CAPTURE_CALL.fullmatch(command.strip()) is None


def get_capture_words(command: str) -> list[str] | None:
    # The words after one optional leading `cd <dir> &&`, or
    # None when anything else could print beside the script.
    lexer = shlex.shlex(command, posix=True, punctuation_chars=True)
    lexer.whitespace_split = True
    try:
        words = list(lexer)
    except ValueError:
        return None
    if words[:1] == ["cd"] and words[2:3] == ["&&"]:
        words = words[3:]
    return None if any(SHELL_OPERATOR.match(word) for word in words) else words


def runs_capture_in_pipe_or_chain(command: str) -> bool:
    lexer = shlex.shlex(command.replace("\n", NEWLINE_AS_CHAIN_SEPARATOR), posix=True, punctuation_chars=True)
    lexer.whitespace_split = True
    try:
        words = list(lexer)
    except ValueError:
        return False
    if words[:1] == ["cd"] and words[2:3] == ["&&"]:
        words = words[3:]
    previous_words = [None, *words[:-1]]
    runs_capture = any(
        Path(word).name == CAPTURE_SCRIPT_NAME
        and (previous is None or previous in CAPTURE_COMMAND_STARTS or Path(previous).name.startswith("python"))
        for word, previous in zip(words, previous_words)
    )
    return runs_capture and any(word in CAPTURE_CHAIN_OPERATORS for word in words)


def is_trusted_capture_script(word: str) -> bool:
    # A relative path would resolve against this hook's cwd, not
    # the dir the call moved to, so only absolute ones count.
    if not word.startswith(("/", "~/")):
        return False
    script = Path(word).expanduser().resolve()
    stamp_source = script.parent.parent / "hooks" / "lib" / "tdd_evidence_stamp.py"
    is_known_path = script in {path.resolve() for path in CAPTURE_SCRIPTS}
    return is_known_path and is_committed_unchanged(script) and is_committed_unchanged(stamp_source)


def is_lone_capture_call(command: str) -> bool:
    words = None if can_run_other_code(command) else get_capture_words(command)
    return bool(words) and is_trusted_capture_script(words[0])


def hide_capture_free_text(command: str) -> str:
    if not is_lone_capture_call(command):
        return command
    free_text_spans = []
    is_free_text_value = False
    for match in CAPTURE_CALL_WORD.finditer(command):
        word = shlex.split(match.group())[0]
        if word == END_OF_OPTIONS:
            break
        if is_free_text_value or word.startswith(CAPTURE_ATTACHED_FREE_TEXT_PREFIXES):
            free_text_spans.append(match.span())
        is_free_text_value = word in CAPTURE_FREE_TEXT_OPTIONS
    for start, end in reversed(free_text_spans):
        command = command[:start] + HIDDEN_FREE_TEXT + command[end:]
    return command


def get_result_text(block: dict) -> str:
    content = block.get("content")
    if isinstance(content, list):
        return "\n".join(str(part.get("text", "")) for part in content if isinstance(part, dict))
    return content if isinstance(content, str) else ""


def iter_content_blocks(records: list[dict]) -> Iterator[tuple[object, dict, object]]:
    # (record type, block, record timestamp) for every content
    # block, in order.
    for record in records:
        message = record.get("message")
        content = message.get("content") if isinstance(message, dict) else None
        for block in content if isinstance(content, list) else []:
            if isinstance(block, dict):
                yield record.get("type"), block, record.get("timestamp")


def is_capture_call_block(record_type: object, block: dict) -> bool:
    tool_input = block.get("input")
    command = tool_input.get("command") if isinstance(tool_input, dict) else None
    is_bash_call = record_type == "assistant" and block.get("name") == "Bash"
    return is_bash_call and isinstance(command, str) and is_lone_capture_call(command)


def has_backgrounded_capture_call(records: list[dict]) -> bool:
    return any(
        is_capture_call_block(record_type, block) and block["input"].get("run_in_background") is True
        for record_type, block, _ in iter_content_blocks(records)
    )


def get_capture_guidance(records: list[dict], vendor: str) -> str:
    background_note = BACKGROUND_CAPTURE_NOTE if has_backgrounded_capture_call(records) else ""
    codex_guidance = CODEX_CAPTURE_GUIDANCE if vendor == vendor_adapter.VENDOR_CODEX else ""
    return background_note + CAPTURE_GUIDANCE + codex_guidance


def get_final_stamp(output: str) -> tuple[str, str] | None:
    # The script prints its stamp last, so a stamp-shaped line
    # anywhere earlier came from something else in that call.
    lines = output.strip().splitlines()
    match = STAMP_LINE.match(lines[-1]) if lines else None
    return (match.group(1), match.group(2)) if match else None


class CaptureWindow(NamedTuple):
    launched: int
    finished: int
    command: str
    launched_at: object


def get_capture_windows(records: list[dict]) -> dict[tuple[str, str], CaptureWindow]:
    launches = {}
    windows = {}
    for position, (record_type, block, timestamp) in enumerate(iter_content_blocks(records)):
        if is_capture_call_block(record_type, block):
            launches[block.get("id")] = (position, block["input"]["command"], timestamp)
        elif record_type == "user" and (launch := launches.pop(block.get("tool_use_id"), None)) is not None:
            stamp = get_final_stamp(get_result_text(block))
            if stamp is not None:
                windows.setdefault(stamp, CaptureWindow(launch[0], position, launch[1], launch[2]))
    return windows


def get_raw_log_path(command: str) -> str | None:
    # The capture script's own options end at its `--`.
    words = get_capture_words(command) or []
    options = words[1 : words.index(END_OF_OPTIONS)] if END_OF_OPTIONS in words else words[1:]
    paths = [
        option.removeprefix(ATTACHED_LOG_PREFIX) if option.startswith(ATTACHED_LOG_PREFIX) else value
        for option, value in zip(options, [*options[1:], None])
        if option == LOG_OPTION or option.startswith(ATTACHED_LOG_PREFIX)
    ]
    return paths[-1] if paths else None


def get_captured_run(command: str) -> tuple[str, ...] | None:
    words = get_capture_words(command)
    if words is None or END_OF_OPTIONS not in words:
        return None
    leading_cd = command.split("&&", 1)[0].strip() if command.lstrip().startswith("cd ") else ""
    return (leading_cd, *words[words.index(END_OF_OPTIONS) + 1 :])
